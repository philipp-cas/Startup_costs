# =============================================================================
# Gaskraftwerke (Nicht_KWK) DE 2024 – Komplettskript (übersichtlich & stark kommentiert)
#
# Pipeline:
#   1) Konfiguration & Hilfsfunktionen
#   2) Daten laden (Output je Unit, Unavailability, Redispatch)
#   3) Installed Capacity je Unit (IC, 99.5%-Quantil des Outputs) & MSO
#   4) Valid-Logik (Hysterese + Ausschluss Unavailability/Redispatch)
#   5) Markt & Kostenreihen (DA-Preis, EUA, Gas → mc_base_th)
#   6) Unit-spezifische MC_el_full / MC_el_mso (inkl. OTHER_VOM_ELEC)
#   7) Heuristischer Dispatch (Profit-Integral, Ride-through, UA/RD-Regeln)
#   8) Aggregation (nur Valid)
#   9) Evaluation (MAE/Bias) + Klassifikation (ON/OFF, inkl. #Valid-Stunden)
#  10) Sensitivität der Startup-Kosten (aggregiert & je Unit)
#
# Wichtige Modellregeln:
#   • UA/RD-Stunden sind harte OFF-Stunden (keine modellierte Produktion).
#   • (optional) Nie Start in einen Profit-Block, der UA oder RD enthält.
#   • Valid-Stunden: OFF ohne UA/RD ODER kompletter ON-Cycle ohne UA/RD.
# =============================================================================

# == 1) Setup & Imports =======================================================

import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sqlalchemy import create_engine

# --- 1.1 Parameter -----------------------------------------------------------
DB_USER   = os.getenv("UEE_DB_USER")
DB_PASS   = os.getenv("UEE_DB_PASSWORD")
HOST      = "132.252.60.112"
PORT      = 3306
DB_ENTSOE = "ENTSOE"
DB_MISC   = "MISC"
DB_FUELS  = "DATASTREAM"

YEAR = 2024
T0   = pd.Timestamp(f"{YEAR}-01-01 00:00:00")
T1   = pd.Timestamp(f"{YEAR}-12-31 23:00:00")
FULL_INDEX = pd.date_range(T0, T1, freq="h", tz="UTC").tz_convert(None)

# Units: Name, UnitID, MSO [MW], eta_full
UNITS = {
    "Irsching 4"           : {"UnitID": "11WD2IRG4000061X", "MSO": 327.25, "eta_full": 0.61},
    "Irsching 5"           : {"UnitID": "11WD2IRG5000062N", "MSO": 249.40, "eta_full": 0.57},
    "Herdecke 6"           : {"UnitID": "11WD7HERD2G-H6-X", "MSO": 200.78, "eta_full": 0.61},
    "Hamm-Uentrop Block 20": {"UnitID": "11WD7KWHU1GBL20B", "MSO": 245.45, "eta_full": 0.61},
    "Knapsack 2"           : {"UnitID": "11WD7KWKN-20-EEW", "MSO": 235.80, "eta_full": 0.61},
}
UNIT_IDS   = [v["UnitID"] for v in UNITS.values()]
UNIT_NAMES = {v["UnitID"]: k for k, v in UNITS.items()}
UNIT_MSO   = {v["UnitID"]: v["MSO"] for v in UNITS.values()}
ETA_FULL   = {v["UnitID"]: v["eta_full"] for v in UNITS.values()}

# Markt- & Modellparameter
EF_CO2  = 0.201                   # tCO2/MWh_el
HV_CORR = 1/0.91                  # €/MWh_th-Anpassung (Gas LHV->HHV)
DELTA_MSO_PP = 0.06               # eta_mso = eta_full - 0.06
STARTUP_COST_DEFAULT = 80.0       # €/MW
ON_THRESHOLD_MW      = 2.0        # Schwelle für ON-Erkennung (Hysterese)
OTHER_VOM_ELEC       = 2.0        # €/MWh_el (sonstige variable Kosten)

# Optionale Start-Restriktionen (Profitblock enthält Störung?)
STRICT_UA_NO_START = True   # nie in Profit-Block starten, der UA enthält
STRICT_RD_NO_START = True   # nie in Profit-Block starten, der RD enthält

# Sensitivitätsparameter
DEFAULT_COST_GRID  = np.arange(0, 201, 10)

# == 1.2 Hilfsfunktionen ======================================================

def eta_mso_from_eta_full(eta_full: float, delta_pp: float = DELTA_MSO_PP) -> float:
    """Unit-spezifischer MSO-Wirkungsgrad: eta_mso = eta_full - delta_pp (Floor 0.01)."""
    if pd.isna(eta_full):
        return np.nan
    return max(eta_full - delta_pp, 0.01)

def safe_quantile(s: pd.Series, q: float) -> float:
    """Robustes Quantil; nutzt 'higher' (pandas≥1.5) bzw. 'interpolation' fallback."""
    s = s.dropna()
    if s.empty:
        return np.nan
    try:
        return float(s.quantile(q, method="higher"))
    except TypeError:
        return float(s.quantile(q, interpolation="higher"))

def dt_hours_from_index(idx: pd.DatetimeIndex) -> pd.Series:
    """
    Robuste Δt-Bestimmung in Stunden (für unregelmäßige Stempel).
    Beispiel: Viertelstunden → dt_h = 0.25, Stunden → 1.0. Bei Lücken: medianes Δt.
    """
    dt = pd.Series(idx, index=idx)
    dt_h = (dt.shift(-1) - dt).dt.total_seconds().div(3600.0)
    if dt_h.dropna().empty:
        return pd.Series(1.0, index=idx)
    return dt_h.fillna(dt_h.dropna().median()).clip(lower=0.0)

# == 2) Datenzugang ===========================================================

def make_engines():
    return (
        create_engine(f"mysql://{DB_USER}:{DB_PASS}@{HOST}:{PORT}/{DB_ENTSOE}"),
        create_engine(f"mysql://{DB_USER}:{DB_PASS}@{HOST}:{PORT}/{DB_MISC}"),
        create_engine(f"mysql://{DB_USER}:{DB_PASS}@{HOST}:{PORT}/{DB_FUELS}"),
    )

def load_unit_output(engine_entsoe) -> pd.DataFrame:
    """ENTSO-E: Stunden-Output je Unit (index=DateTime, columns=UnitID)."""
    q_spec = f"""
    SELECT TimeSeriesID, UnitID
    FROM spec_old
    WHERE FileName='ActualGenerationOutputPerGenerationUnit_16.1.A'
      AND ResolutionCode='PT60M'
      AND Specification='Output'
      AND MapTypeCode LIKE '%%CTA%%'
      AND UnitID IN ({",".join([f"'{u}'" for u in UNIT_IDS])})
    """
    spec = pd.read_sql_query(q_spec, engine_entsoe)
    if spec.empty:
        raise RuntimeError("Keine passenden TimeSeriesIDs für die Units.")
    ts_ids = ",".join(map(str, spec["TimeSeriesID"].unique()))
    q_vals = f"""
    SELECT TimeSeriesID, DateTime, Value
    FROM vals_old
    WHERE TimeSeriesID IN ({ts_ids})
      AND DateTime >= '{T0:%Y-%m-%d %H:%M:%S}'
      AND DateTime <= '{T1:%Y-%m-%d %H:%M:%S}'
    """
    vals = pd.read_sql_query(q_vals, engine_entsoe)
    vals["DateTime"] = pd.to_datetime(vals["DateTime"])
    vals = vals.merge(spec[["TimeSeriesID","UnitID"]], on="TimeSeriesID", how="left")
    out = vals.pivot_table(index="DateTime", columns="UnitID", values="Value", aggfunc="mean").sort_index()
    return out.reindex(FULL_INDEX)

def load_unavailability(engine_misc) -> pd.DataFrame:
    """MISC: Unavailability-Flags je Unit (0/1) im Stundenraster."""
    q_ua = f"""
    SELECT GenerationUnitCode AS UnitID, DateTime
    FROM UnavailabilityTimeSeries
    WHERE GenerationUnitCode IN ({",".join([f"'{u}'" for u in UNIT_IDS])})
      AND DateTime >= '{T0:%Y-%m-%d %H:%M:%S}'
      AND DateTime <= '{T1:%Y-%m-%d %H:%M:%S}'
    """
    ua_raw = pd.read_sql_query(q_ua, engine_misc)
    ua_raw["DateTime"] = pd.to_datetime(ua_raw["DateTime"], utc=True, errors="coerce").dt.floor("h")
    ua_raw = ua_raw.dropna(subset=["DateTime"]).drop_duplicates(subset=["UnitID","DateTime"])
    ua = pd.DataFrame(0, index=FULL_INDEX, columns=UNIT_IDS, dtype="int8")
    for uid, g in ua_raw.groupby("UnitID"):
        hrs = g["DateTime"].dt.tz_convert(None)
        ua.loc[ua.index.isin(hrs), uid] = 1
    return ua

def load_redispatch_flags(engine_misc) -> pd.DataFrame:
    """MISC: Redispatch (15-min) → Stundenflag (max > 0)."""
    q_rd = f"""
    SELECT EIC AS UnitID, BeginUTC, EndUTC, MAX_MW
    FROM NetztransparenzRedispatchMatch
    WHERE EIC IN ({",".join([f"'{u}'" for u in UNIT_IDS])})
      AND EndUTC   > '{T0:%Y-%m-%d %H:%M:%S}'
      AND BeginUTC < '{(T1 + pd.Timedelta(hours=1)):%Y-%m-%d %H:%M:%S}'
    """
    rd_raw = pd.read_sql_query(q_rd, engine_misc)
    rd_raw["BeginUTC"] = pd.to_datetime(rd_raw["BeginUTC"], utc=True, errors="coerce")
    rd_raw["EndUTC"]   = pd.to_datetime(rd_raw["EndUTC"],   utc=True, errors="coerce")
    rd_raw = rd_raw.dropna(subset=["UnitID","BeginUTC","EndUTC","MAX_MW"])
    rd_raw = rd_raw[rd_raw["EndUTC"] > rd_raw["BeginUTC"]]
    q_index = pd.date_range(T0, T1 + pd.Timedelta(hours=1) - pd.Timedelta(minutes=15),
                            freq="15min", tz="UTC").tz_convert(None)
    rd_q = pd.DataFrame(0.0, index=q_index, columns=UNIT_IDS)
    for uid, g in rd_raw.groupby("UnitID"):
        s = pd.Series(0.0, index=q_index)
        for _, r in g.iterrows():
            rng = pd.date_range(start=r["BeginUTC"], end=r["EndUTC"],
                                freq="15min", inclusive="left").tz_convert(None)
            rng = rng[(rng >= q_index[0]) & (rng <= q_index[-1])]
            if len(rng):
                s.loc[rng] = np.maximum(s.loc[rng].to_numpy(), float(r["MAX_MW"]))
        rd_q[uid] = s
    rd_h = (rd_q.resample("h").max().reindex(FULL_INDEX).fillna(0.0) > 0.0).astype("int8")
    return rd_h

def estimate_ic(out_piv: pd.DataFrame) -> dict:
    """IC je Unit = 99.5%-Quantil ('higher')."""
    return {uid: safe_quantile(out_piv[uid], 0.995) for uid in out_piv.columns}

# == 3) Valid-Logik ===========================================================

def build_valid_wide(out_piv: pd.DataFrame,
                     ua_piv: pd.DataFrame,
                     rd_h: pd.DataFrame) -> pd.DataFrame:
    """
    Valid=1, wenn …
      • OFF-Stunde (Output < ON_THRESHOLD_MW) und in *dieser* Stunde UA==0 & RD==0, ODER
      • ON-Cycle (per Hysterese erkannt), und im *gesamten* Cycle kein UA/RD auftritt.
    Sonst Valid=0.
    → D.h. bei UA/RD innerhalb eines ON-Cycles wird der ganze ON-Cycle invalidiert.
    """
    def _valid_series_for_unit(out: pd.Series, ua: pd.Series, rd: pd.Series) -> pd.Series:
        g = pd.DataFrame({
            "Output": out.astype(float),
            "UA":     ua.fillna(0).astype("int8"),
            "RD":     rd.fillna(0).astype("int8"),
        }).reindex(FULL_INDEX)

        # Hysterese-ON/OFF:
        dt_h = g.index.to_series().diff().dt.total_seconds().fillna(3600)/3600.0
        gap  = dt_h.ne(1.0)
        state = pd.Series(0, index=g.index, dtype="int8")
        prev = 0
        for i, ts in enumerate(g.index):
            outv = float(g.at[ts, "Output"]) if pd.notna(g.at[ts, "Output"]) else 0.0
            if   prev == 0 and outv >= ON_THRESHOLD_MW: prev = 1
            elif prev == 1 and outv  > 0:               prev = 1
            else:                                       prev = 0
            if gap.iat[i]: prev = 0
            state.iat[i] = prev

        borders  = (state != state.shift(1).fillna(0)) | gap
        cycle_id = borders.cumsum()
        ua_or_rd = ((g["UA"] == 1) | (g["RD"] == 1)).astype("int8")

        valid = pd.Series(0, index=g.index, dtype="int8")
        # A) OFF + keine Störung → gültig
        off_mask = state.eq(0) & ua_or_rd.eq(0)
        valid.loc[off_mask] = 1
        # B) ON-Cycle komplett gültig, falls *keine* Störung im Cycle
        for _, grp in g.groupby(cycle_id, sort=True):
            if int(state.loc[grp.index[0]]) != 1:
                continue
            if ua_or_rd.loc[grp.index].sum() > 0:
                continue
            valid.loc[grp.index] = 1
        return valid.astype("Int8")

    valid_cols = []
    for uid in UNIT_IDS:
        v = _valid_series_for_unit(out_piv[uid], ua_piv[uid], rd_h[uid]).rename(uid)
        valid_cols.append(v)
    valid_wide = pd.concat(valid_cols, axis=1).reindex(FULL_INDEX, columns=UNIT_IDS)
    return valid_wide

# == 4) Markt & Kostenreihen ==================================================

def load_market_series(engine_entsoe, engine_fuels) -> pd.DataFrame:
    """Spalten: da_price, EUA_spot, gas_fD_01, mc_base_th (thermisch)."""
    tsids = pd.read_sql_query("""
        SELECT TimeSeriesID FROM spec_old
        WHERE FileName='DayAheadPrices_12.1.D' AND MapCode='DE_LU' AND ResolutionCode='PT60M'
    """, engine_entsoe)
    if tsids.empty:
        raise RuntimeError("Kein TSID für DA-Preis DE_LU gefunden.")
    ids = ", ".join(map(str, tsids["TimeSeriesID"].unique()))
    vals = pd.read_sql_query(f"""
        SELECT DateTime, Value FROM vals_old
        WHERE TimeSeriesID IN ({ids})
          AND DateTime >= '{T0:%Y-%m-%d %H:%M:%S}'
          AND DateTime <= '{T1:%Y-%m-%d %H:%M:%S}'
    """, engine_entsoe)
    vals["DateTime"] = pd.to_datetime(vals["DateTime"])
    da_price = vals.set_index("DateTime")["Value"].sort_index().to_frame("da_price")

    fuels = (
        pd.read_sql_query("SELECT Date AS DateTime, name, Value FROM datastream", engine_fuels)
          .assign(DateTime=lambda d: pd.to_datetime(d["DateTime"]))
          .query("name in ['EUA_spot','gas_fD_01']")
          .pivot(index="DateTime", columns="name", values="Value").sort_index()
    )

    mkt = (
        pd.DataFrame(index=FULL_INDEX)
          .join(da_price.resample("h").ffill())
          .join(fuels.resample("h").ffill())
          .ffill().bfill()
    )
    mkt["mc_base_th"] = mkt["EUA_spot"] * EF_CO2 + mkt["gas_fD_01"] * HV_CORR
    return mkt

def add_unit_marginal_costs(market_df: pd.DataFrame) -> pd.DataFrame:
    """
    Elektrische MCs je Unit (€/MWh_el), inkl. OTHER_VOM_ELEC:
      MC_full = mc_base_th / eta_full + OTHER_VOM_ELEC
      MC_mso  = mc_base_th / eta_mso  + OTHER_VOM_ELEC
    """
    df = market_df.copy()
    for uid in UNIT_IDS:
        eta_f = ETA_FULL.get(uid, np.nan)
        eta_m = eta_mso_from_eta_full(eta_f)
        df[f"MC_el_full_{uid}"] = (df["mc_base_th"] / eta_f + OTHER_VOM_ELEC)
        df[f"MC_el_mso_{uid}"]  = (df["mc_base_th"] / eta_m + OTHER_VOM_ELEC)
    return df

# == 5) Heuristischer Dispatch ===============================================

def modeled_unit_power(
    uid: str,
    price: pd.Series,
    mc_base_th: pd.Series,
    ic_cap_mw: float,
    mso_mw: float,
    eta_full_unit: float,
    startup_cost_per_mw: float,
    ua_series: pd.Series | None = None,
    rd_series: pd.Series | None = None,
    *,
    strict_ua_no_start: bool = STRICT_UA_NO_START,
    strict_rd_no_start: bool = STRICT_RD_NO_START,
) -> pd.Series:
    """
    Liefert modellierte Leistung (MW) einer Unit.
    Regeln:
      • UA==1 oder RD==1 → harte OFF-Stunde (0 MW).
      • Start in Profit-Block optional verboten, wenn Block UA/RD enthält.
      • Innerhalb Profit-Stunde: Wähle pro Stunde den besseren Modus (FULL vs. MSO).
      • In Verlust-Blöcken: Ride-through auf MSO nur, wenn Loss-Integral(MSO) < Startup.
    """
    if pd.isna(eta_full_unit) or eta_full_unit <= 0:
        return pd.Series(0.0, index=price.index)

    idx = price.index
    price = price.astype(float).reindex(idx)
    mc_base_th = mc_base_th.astype(float).reindex(idx)
    if ua_series is not None: ua_series = ua_series.reindex(idx)
    if rd_series is not None: rd_series = rd_series.reindex(idx)

    eta_mso = eta_mso_from_eta_full(eta_full_unit)
    mc_full = (mc_base_th / float(eta_full_unit) + OTHER_VOM_ELEC).astype(float)
    mc_mso  = (mc_base_th / float(eta_mso)       + OTHER_VOM_ELEC).astype(float)

    power, _ = dispatch_blockwise_for_unit(
        price=price, mc_full=mc_full, mc_mso=mc_mso,
        IC=float(ic_cap_mw), MSO=float(mso_mw),
        UA=ua_series, RD=rd_series,
        startup_cost_per_MW=float(startup_cost_per_mw),
        strict_ua_no_start=strict_ua_no_start,
        strict_rd_no_start=strict_rd_no_start,
    )
    return power

def dispatch_blockwise_for_unit(
    price: pd.Series,
    mc_full: pd.Series,
    mc_mso: pd.Series,
    IC: float,
    MSO: float,
    UA: pd.Series | None,
    RD: pd.Series | None,
    startup_cost_per_MW: float,
    *,
    strict_ua_no_start: bool = STRICT_UA_NO_START,
    strict_rd_no_start: bool = STRICT_RD_NO_START,
) -> tuple[pd.Series, pd.Series]:
    """
    Heuristischer Dispatcher (v2.1) – **ausführlich**:

    1) **Profit-Block** (g_on > 0):
       • Vor Start aus OFF:
         - Berechne das **Profit-Integral** über den gesamten bevorstehenden Profit-Block:
             g_on = max{ (p-mc_full)*IC, (p-mc_mso)*MSO, 0 } * dt_h  (stundenweise)
             ProfitIntegral = Σ g_on über Block
         - **Startup-Kosten**: Startup = startup_cost_per_MW * IC
         - Starte NUR, wenn ProfitIntegral ≥ Startup.
         - (optional) Starte **nie**, wenn der Block **UA** oder **RD** enthält
           (gesteuert über strict_ua_no_start / strict_rd_no_start).
       • Wenn online: entscheide pro Stunde den Modus mit der größeren Marge
         (FULL vs. MSO, stundenweise).
       • Tritt innerhalb des Blocks UA/RD auf → die betroffenen Stunden sind OFF; Zustand
         wird konservativ auf OFF gesetzt (Blockende oder neuer Start später möglich).

    2) **Loss-Block** (g_on == 0):
       • Wenn online: **Ride-through** auf MSO, falls
           LossIntegral = Σ (mc_mso - p)_+ * MSO * dt_h  <  Startup
         sonst Abschalten.
       • UA/RD erzwingen immer OFF (auch im Ride-through).

    3) **Harte Regeln**:
       • UA==1 oder RD==1 → Stunde OFF, niemals Leistung (doppelt abgesichert).
       • dt_h (Stundenlängen) gewichten die Integrale korrekt bei unregelmäßigen Zeitreihen.

    Rückgabe:
      power (MW je Stunde), decision (OFF / ON_MSO / ON_FULL)
    """
    idx  = price.index
    dt_h = dt_hours_from_index(idx)

    # UA/RD aufbereiten (0/1 auf idx)
    ua = UA.reindex(idx).fillna(0).astype(int) if UA is not None else None
    rd = RD.reindex(idx).fillna(0).astype(int) if RD is not None else None

    # stündliche (€/h)*dt-Gewinne
    g_full = (price - mc_full).astype(float) * float(IC)  * dt_h
    g_mso  = (price - mc_mso).astype(float)  * float(MSO) * dt_h
    g_on   = pd.concat([g_full, g_mso, pd.Series(0.0, index=idx)], axis=1).max(axis=1)
    is_profit = g_on > 0

    dec   = pd.Series("OFF", index=idx, dtype=object)
    power = pd.Series(0.0,   index=idx)

    on = False
    t = 0
    n = len(idx)
    while t < n:
        # Harte OFF-Stunden
        if (ua is not None and ua.iloc[t] == 1) or (rd is not None and rd.iloc[t] == 1):
            dec.iloc[t] = "OFF"; power.iloc[t] = 0.0
            on = False; t += 1; continue

        if is_profit.iloc[t]:
            # --- Profit-Block [t : t_end) ---
            t_end = t
            while t_end < n and is_profit.iloc[t_end]:
                t_end += 1
            block = idx[t:t_end]

            # (Option) Start in Block mit UA/RD verbieten
            block_has_ua = (ua is not None) and ua.loc[block].any()
            block_has_rd = (rd is not None) and rd.loc[block].any()
            if not on:
                if (strict_ua_no_start and block_has_ua) or (strict_rd_no_start and block_has_rd):
                    t = t_end
                    continue
                profit_int  = float(g_on.loc[block].sum())
                startup_tot = float(startup_cost_per_MW) * float(IC)
                if profit_int >= startup_tot:
                    on = True
                else:
                    t = t_end
                    continue

            # Online → pro Stunde FULL/MSO nach Marge
            mask_full = g_full.loc[block] >= g_mso.loc[block]
            dec.loc[block[mask_full]]  = "ON_FULL"; power.loc[block[mask_full]]  = float(IC)
            dec.loc[block[~mask_full]] = "ON_MSO";  power.loc[block[~mask_full]] = float(MSO)

            # UA/RD innerhalb des Blocks → betroffene Stunden OFF + Zustand auf OFF
            if ua is not None:
                bad = ua.loc[block].eq(1)
                if bad.any():
                    dec.loc[block[bad]] = "OFF"; power.loc[block[bad]] = 0.0
                    on = False
            if rd is not None:
                bad = rd.loc[block].eq(1)
                if bad.any():
                    dec.loc[block[bad]] = "OFF"; power.loc[block[bad]] = 0.0
                    on = False

            t = t_end

        else:
            # --- Loss-Block [t : t_end) ---
            t_end = t
            while t_end < n and not is_profit.iloc[t_end]:
                t_end += 1
            block = idx[t:t_end]

            if on:
                loss_hourly = (mc_mso.loc[block] - price.loc[block]).clip(lower=0.0) * float(MSO) * dt_h.loc[block]
                loss_int    = float(loss_hourly.sum())
                startup_tot = float(startup_cost_per_MW) * float(IC)
                if loss_int < startup_tot:
                    # Durchfahren, aber UA/RD hart OFF
                    dec.loc[block] = "ON_MSO"; power.loc[block] = float(MSO)
                    if ua is not None:
                        bad = ua.loc[block].eq(1)
                        if bad.any():
                            dec.loc[block[bad]] = "OFF"; power.loc[block[bad]] = 0.0
                            on = False
                    if rd is not None:
                        bad = rd.loc[block].eq(1)
                        if bad.any():
                            dec.loc[block[bad]] = "OFF"; power.loc[block[bad]] = 0.0
                            on = False
                else:
                    on = False
            t = t_end

    # Doppelsicherung: nie Produktion in UA/RD-Stunden
    if ua is not None:
        m = ua.eq(1)
        dec.loc[m] = "OFF"; power.loc[m] = 0.0
    if rd is not None:
        m = rd.eq(1)
        dec.loc[m] = "OFF"; power.loc[m] = 0.0

    return power, dec

def dispatch_all_units(market_df, ic_est, ua_piv, rd_piv, startup_cost=STARTUP_COST_DEFAULT):
    """
    Batch-Dispatch für alle Units → Wide-DFs: Decision & Power.
    UA/RD werden hart berücksichtigt; Start-Verbote gemäß globalen Schaltern.
    """
    results = []
    for uid in UNIT_IDS:
        power, dec = dispatch_blockwise_for_unit(
            price   = market_df["da_price"],
            mc_full = market_df[f"MC_el_full_{uid}"],
            mc_mso  = market_df[f"MC_el_mso_{uid}"],
            IC      = float(ic_est.get(uid, np.nan)),
            MSO     = float(UNIT_MSO.get(uid, 0.0)),
            UA      = ua_piv[uid],
            RD      = rd_piv[uid],
            startup_cost_per_MW = float(startup_cost),
            strict_ua_no_start = STRICT_UA_NO_START,
            strict_rd_no_start = STRICT_RD_NO_START,
        )
        df = pd.DataFrame({
            ("DispatchDecision", uid): dec.values,
            ("DispatchPower_MW", uid): power.values,
        }, index=market_df.index)
        results.append(df)
    wide = pd.concat(results, axis=1)
    wide.columns.names = ["Metric","UnitID"]
    return wide

# == 6) Aggregation (nur Valid) ==============================================

def build_aggregated_series(out_piv, ic_est, valid_wide):
    """
    Aggregiert über Units je Stunde **nur über Valid==1**:
      • Aggregated_Output        = ∑ Output_valid
      • Aggregated_Availability  = ∑ IC (nur Units mit Valid==1)
    """
    out_valid = out_piv.where(valid_wide.eq(1), 0.0)
    agg_output = out_valid.sum(axis=1).rename("Aggregated_Output")

    ic_series = pd.DataFrame({u: float(ic_est.get(u, np.nan)) for u in out_piv.columns},
                             index=out_piv.index)
    ic_valid  = ic_series.where(valid_wide.eq(1), 0.0)
    agg_avail = ic_valid.sum(axis=1).rename("Aggregated_Availability")
    return agg_output, agg_avail

# == 7) Evaluation & Plots (MAE/Bias & Klassifikation) ========================

def metrics_per_unit(modeled_wide, actual_wide, valid_wide) -> pd.DataFrame:
    """MAE & Bias je Unit (nur Valid). Bias>0: Modell überschätzt; Bias<0: Modell unterschätzt."""
    rows = []
    for uid in UNIT_IDS:
        y_hat = modeled_wide[uid].where(valid_wide[uid].eq(1), 0.0)
        y     = actual_wide[uid].where(valid_wide[uid].eq(1), 0.0)
        mask = y.notna() & y_hat.notna()
        if mask.any():
            diff = (y_hat[mask] - y[mask]).astype(float)
            mae  = float(diff.abs().mean())
            bias = float(diff.mean())
            n    = int(mask.sum())
        else:
            mae = bias = np.nan; n = 0
        rows.append({"UnitID": uid, "UnitName": UNIT_NAMES.get(uid, uid),
                     "n_hours_valid": n, "MAE_MW": mae, "Bias_MW": bias})
    return pd.DataFrame(rows).sort_values("UnitName")

# --- Klassifikation (per Unit) ----------------------------------------------

def unit_classification_and_plots(uid: str,
                                  modeled_wide: pd.DataFrame,
                                  actual_wide: pd.DataFrame,
                                  valid_wide: pd.DataFrame,
                                  *,
                                  threshold: float = ON_THRESHOLD_MW,
                                  start=None, end=None):
    """
    Per-Unit: ON-Stunden (Modell vs. Realität) + Konfusionsmatrix.
    • ON, wenn Leistung ≥ threshold.
    • Es werden nur Stunden mit Valid==1 der Unit bewertet.
    """
    sidx = modeled_wide.index
    if start or end:
        s = pd.to_datetime(start) if start else sidx.min()
        e = pd.to_datetime(end)   if end   else sidx.max()
    else:
        s, e = sidx.min(), sidx.max()

    yhat = modeled_wide[uid].loc[s:e]
    y    = actual_wide[uid].loc[s:e]
    v    = valid_wide[uid].loc[s:e].astype(int)

    mask_valid = v.eq(1)
    valid_hours = int(mask_valid.sum())

    m_on = yhat.where(mask_valid, 0.0).ge(threshold).astype(int)
    a_on = y.where(mask_valid, 0.0).ge(threshold).astype(int)

    TP = int(((m_on == 1) & (a_on == 1)).sum())
    FP = int(((m_on == 1) & (a_on == 0)).sum())
    FN = int(((m_on == 0) & (a_on == 1)).sum())
    TN = int(((m_on == 0) & (a_on == 0)).sum())

    hours_model = int((m_on == 1).sum())
    hours_real  = int((a_on == 1).sum())

    prec  = TP / (TP + FP) if (TP + FP) > 0 else np.nan
    rec   = TP / (TP + FN) if (TP + FN) > 0 else np.nan
    f1    = 2 * prec * rec / (prec + rec) if prec > 0 and rec > 0 else np.nan
    acc   = (TP + TN) / (TP + TN + FP + FN) if (TP + TN + FP + FN) > 0 else np.nan

    # Visualisierung
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    ax1.bar(["Modell ON", "Real ON"], [hours_model, hours_real])
    ax1.set_title(f"{UNIT_NAMES.get(uid, uid)} — ON-Stunden (nur Valid)\n(Schwelle = {threshold:.1f} MW)")
    ax1.set_ylabel("Stunden")

    ax2.bar(["TP", "FP", "FN", "TN"], [TP, FP, FN, TN])
    ax2.set_title(f"{UNIT_NAMES.get(uid, uid)} — Konfusionsmatrix (nur Valid)")
    for x, yv in zip(["TP","FP","FN","TN"], [TP,FP,FN,TN]):
        ax2.text(x, yv, str(yv), ha="center", va="bottom", fontsize=9)

    plt.tight_layout()
    plt.show()

    return {
        "UnitID": uid,
        "UnitName": UNIT_NAMES.get(uid, uid),
        "threshold_MW": float(threshold),
        "valid_hours": valid_hours,
        "hours_on_model": hours_model,
        "hours_on_actual": hours_real,
        "TP": TP, "FP": FP, "FN": FN, "TN": TN,
        "precision": prec, "recall": rec, "f1": f1, "accuracy": acc
    }

# --- Klassifikation (aggregiert) --------------------------------------------

def aggregated_classification_and_plots(modeled_wide: pd.DataFrame,
                                        actual_wide: pd.DataFrame,
                                        valid_wide: pd.DataFrame,
                                        *,
                                        threshold_per_unit: float = ON_THRESHOLD_MW,
                                        start=None, end=None):
    """
    Aggregierte Sicht über alle Units:
      • „Aggregiert ON“, wenn Summe der Leistungen ≥ (#Units * threshold_per_unit).
      • Nur Stunden, in denen mind. eine Unit valid ist (any(axis=1)), werden bewertet.
    """
    sidx = modeled_wide.index
    if start or end:
        s = pd.to_datetime(start) if start else sidx.min()
        e = pd.to_datetime(end)   if end   else sidx.max()
    else:
        s, e = sidx.min(), sidx.max()

    modeled_sum = modeled_wide.loc[s:e].where(valid_wide.loc[s:e].eq(1), 0.0).sum(axis=1)
    actual_sum  = actual_wide.loc[s:e].where(valid_wide.loc[s:e].eq(1), 0.0).sum(axis=1)

    mask_any_valid = valid_wide.loc[s:e].eq(1).any(axis=1)
    valid_hours = int(mask_any_valid.sum())

    n_units = len(UNIT_IDS)
    agg_threshold = n_units * float(threshold_per_unit)

    m_on = modeled_sum.where(mask_any_valid, 0.0).ge(agg_threshold).astype(int)
    a_on = actual_sum.where(mask_any_valid, 0.0).ge(agg_threshold).astype(int)

    TP = int(((m_on == 1) & (a_on == 1) & mask_any_valid).sum())
    FP = int(((m_on == 1) & (a_on == 0) & mask_any_valid).sum())
    FN = int(((m_on == 0) & (a_on == 1) & mask_any_valid).sum())
    TN = int(((m_on == 0) & (a_on == 0) & mask_any_valid).sum())

    hours_model = int(((m_on == 1) & mask_any_valid).sum())
    hours_real  = int(((a_on == 1) & mask_any_valid).sum())

    prec  = TP / (TP + FP) if (TP + FP) > 0 else np.nan
    rec   = TP / (TP + FN) if (TP + FN) > 0 else np.nan
    f1    = 2 * prec * rec / (prec + rec) if prec > 0 and rec > 0 else np.nan
    acc   = (TP + TN) / (TP + TN + FP + FN) if (TP + TN + FP + FN) > 0 else np.nan

    # Visualisierung
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    ax1.bar(["Modell ON", "Real ON"], [hours_model, hours_real])
    ax1.set_title(f"Aggregiert — ON-Stunden (nur Valid)\n(Schwelle = {agg_threshold:.1f} MW)")
    ax1.set_ylabel("Stunden")

    ax2.bar(["TP", "FP", "FN", "TN"], [TP, FP, FN, TN])
    ax2.set_title("Aggregierte Konfusionsmatrix (nur Valid)")
    for x, yv in zip(["TP","FP","FN","TN"], [TP,FP,FN,TN]):
        ax2.text(x, yv, str(yv), ha="center", va="bottom", fontsize=9)

    plt.tight_layout()
    plt.show()

    return {
        "n_units": n_units,
        "agg_threshold_MW": agg_threshold,
        "valid_hours": valid_hours,
        "hours_on_model": hours_model,
        "hours_on_actual": hours_real,
        "TP": TP, "FP": FP, "FN": FN, "TN": TN,
        "precision": prec, "recall": rec, "f1": f1, "accuracy": acc
    }

# --- Plot: Aggregierte Zeitserie (Valid) + REP -------------------------------

def plot_aggregated(agg_output: pd.Series,
                    agg_avail: pd.Series,
                    modeled_wide: pd.DataFrame,
                    valid_wide: pd.DataFrame,
                    market_df: pd.DataFrame,
                    start, end, *,
                    show_rep: bool = True,
                    title: str = "Aggregiert: Ist, Modell & verfügbare Kapazität — nur Valid-Stunden"):
    """Zeitreihenplot (nur Valid) + optional REP auf 2. Achse."""
    s = pd.to_datetime(start); e = pd.to_datetime(end)

    modeled_agg_valid = modeled_wide.where(valid_wide.eq(1), 0.0).sum(axis=1).rename("Modeled_Aggregated_Valid")
    avail = agg_avail.loc[s:e].astype(float)
    actual = agg_output.loc[s:e].astype(float)
    modeled = modeled_agg_valid.loc[s:e].astype(float)

    fig, ax = plt.subplots(figsize=(12, 5))
    ax.fill_between(avail.index, 0.0, avail.values, alpha=0.15, label="Verfügbare Kapazität (Aggregiert — Valid)")
    ax.plot(actual.index, actual.values, linewidth=1.6, label="Ist (Aggregiert — Valid)", zorder=3)
    ax.plot(modeled.index, modeled.values, linewidth=1.6, linestyle="--", label="Modell (Aggregiert — Valid)", zorder=2)

    ax.set_title(title)
    ax.set_ylabel("MW")
    ax.set_xlabel("Zeit")
    ax.grid(True, linestyle=":", alpha=0.6)
    handles, labels = ax.get_legend_handles_labels()

    if show_rep:
        if not {"da_price", "mc_base_th"}.issubset(market_df.columns):
            raise KeyError("Für REP werden Spalten 'da_price' und 'mc_base_th' benötigt.")
        rep = (market_df["da_price"] / market_df["mc_base_th"]).replace([np.inf, -np.inf], np.nan)
        rep = rep.clip(upper=5).loc[s:e].astype(float)

        ax2 = ax.twinx()
        line_rep, = ax2.plot(rep.index, rep.values, linewidth=1, color="red", label="REP")
        ax2.set_ylabel("REP [–]", color="red")
        ax2.tick_params(axis="y", labelcolor="red")
        ax2.axhline(1.0, color="red", linewidth=1.1, alpha=0.3, linestyle=":")

        handles += [line_rep]; labels += ["REP"]

    ax.legend(handles, labels, loc="upper left")
    plt.tight_layout()
    plt.show()

# == 8) Sensitivität je Unit (nur Valid bewertet) =============================

def per_unit_sensitivity(uid: str, *,
                         cost_grid: np.ndarray | list,
                         price: pd.Series,
                         mc_base_th: pd.Series,
                         actual: pd.Series,
                         valid_mask: pd.Series,
                         ua_series: pd.Series,
                         rd_series: pd.Series,
                         ic_cap_mw: float,
                         mso_mw: float,
                         eta_full_unit: float) -> pd.DataFrame:
    """Für jede Startup-Kostenstufe: MAE & Bias (nur Valid-Stunden, eval_mask)."""
    results = []
    eval_mask = valid_mask.fillna(0).astype(int).eq(1)

    for c in np.array(cost_grid):
        modeled = modeled_unit_power(
            uid=uid, price=price, mc_base_th=mc_base_th,
            ic_cap_mw=ic_cap_mw, mso_mw=mso_mw, eta_full_unit=eta_full_unit,
            startup_cost_per_mw=float(c),
            ua_series=ua_series, rd_series=rd_series,
            strict_ua_no_start=STRICT_UA_NO_START,
            strict_rd_no_start=STRICT_RD_NO_START,
        )
        y  = actual.where(eval_mask, 0.0)
        yh = modeled.where(eval_mask, 0.0)
        mask = eval_mask & y.notna() & yh.notna()
        if mask.any():
            diff = (yh[mask] - y[mask]).astype(float)
            mae  = float(diff.abs().mean())
            bias = float(diff.mean())
            n    = int(mask.sum())
        else:
            mae = bias = np.nan; n = 0
        results.append({"startup_cost_eur_per_MW": float(c), "MAE_MW": mae, "Bias_MW": bias, "n_hours_valid": n})

    return pd.DataFrame(results).sort_values("startup_cost_eur_per_MW").reset_index(drop=True)

# == 9) Unit-Einzelauswertung (Zeitserie + optional Sensitivität) ============

def plot_unit_evaluation(uid: str,
                         plot_start, plot_end, *,
                         startup_cost_per_mw: float = STARTUP_COST_DEFAULT,
                         show_sensitivity: bool = False,
                         cost_grid: np.ndarray | list | None = None,
                         show_rep: bool = False) -> pd.DataFrame | None:
    """Zeitserie (Ist/Modell/Verfügbarkeit – nur Valid) + optional Sensitivitätsplot."""
    name = UNIT_NAMES.get(uid, uid)
    ic   = float(ic_est.get(uid, np.nan))
    mso  = float(UNIT_MSO.get(uid, 0.0))
    etaF = float(ETA_FULL.get(uid, np.nan))

    price   = market_df["da_price"].astype(float).reindex(FULL_INDEX)
    mc_th   = market_df["mc_base_th"].astype(float).reindex(FULL_INDEX)
    actual  = out_piv[uid].astype(float).reindex(FULL_INDEX)
    valid   = valid_wide[uid].astype(int).reindex(FULL_INDEX)
    ua_ser  = ua_piv[uid].astype(int).reindex(FULL_INDEX)
    rd_ser  = rd_h[uid].astype(int).reindex(FULL_INDEX)

    modeled = modeled_unit_power(
        uid=uid, price=price, mc_base_th=mc_th,
        ic_cap_mw=ic, mso_mw=mso, eta_full_unit=etaF,
        startup_cost_per_mw=float(startup_cost_per_mw),
        ua_series=ua_ser, rd_series=rd_ser,
        strict_ua_no_start=STRICT_UA_NO_START,
        strict_rd_no_start=STRICT_RD_NO_START,
    )

    actual_valid  = actual.where(valid.eq(1), 0.0)
    modeled_valid = modeled.where(valid.eq(1), 0.0)
    avail_valid   = pd.Series(0.0, index=FULL_INDEX); avail_valid.loc[valid.eq(1)] = ic

    rep = None
    if show_rep:
        rep = (price / mc_th).replace([np.inf, -np.inf], np.nan).clip(upper=5)

    s = pd.to_datetime(plot_start); e = pd.to_datetime(plot_end)
    if show_sensitivity:
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 7.5), gridspec_kw={"height_ratios":[2.1, 1.2]})
    else:
        fig, ax1 = plt.subplots(1, 1, figsize=(13, 4.8))

    ax1.fill_between(avail_valid.loc[s:e].index, 0.0, avail_valid.loc[s:e].values, alpha=0.18,
                     label="Verfügbare Kapazität (Valid)")
    ax1.plot(actual_valid.loc[s:e].index,  actual_valid.loc[s:e].values, linewidth=1.6, label="Ist (Valid)", zorder=3)
    ax1.plot(modeled_valid.loc[s:e].index, modeled_valid.loc[s:e].values, linewidth=1.6, linestyle="--",
             label=f"Modell (Valid) – Startup={startup_cost_per_mw:.0f} €/MW", zorder=2)
    ax1.set_title(f"{name} — Ist vs. Modell (nur Valid) + verfügbare Kapazität")
    ax1.set_ylabel("MW"); ax1.grid(True, linestyle=":", alpha=0.5); ax1.set_xlim(s, e)

    handles, labels = ax1.get_legend_handles_labels()
    if show_rep and rep is not None:
        ax1b = ax1.twinx()
        line_rep, = ax1b.plot(rep.loc[s:e].index, rep.loc[s:e].values, linewidth=1.0, color="red",
                              label="REP = DA / mc_base_th")
        ax1b.set_ylabel("REP [–]", color="red"); ax1b.tick_params(axis="y", labelcolor="red")
        ax1b.axhline(1.0, color="red", linewidth=1.1, alpha=0.3, linestyle=":")
        handles += [line_rep]; labels += ["REP = DA / mc_base_th"]
    ax1.legend(handles, labels, loc="upper left")
    plt.tight_layout()

    if not show_sensitivity:
        plt.show()
        return None

    if cost_grid is None:
        cost_grid = DEFAULT_COST_GRID

    df_sens = per_unit_sensitivity(
        uid=uid, cost_grid=np.array(cost_grid),
        price=price, mc_base_th=mc_th, actual=actual, valid_mask=valid,
        ua_series=ua_ser, rd_series=rd_ser,
        ic_cap_mw=ic, mso_mw=mso, eta_full_unit=etaF
    )

    ax2.plot(df_sens["startup_cost_eur_per_MW"], df_sens["MAE_MW"],  marker="o", label="MAE")
    ax2.plot(df_sens["startup_cost_eur_per_MW"], df_sens["Bias_MW"], marker="o", label="Bias")
    ax2.set_xlabel("Startup-Kosten [€/MW]"); ax2.set_ylabel("Fehlermaß [MW] (nur Valid)")
    ax2.set_title(f"{name} — Sensitivität (MAE & Bias)")
    ax2.grid(True, linestyle="--", alpha=0.5); ax2.legend()

    plt.tight_layout(); plt.show()
    return df_sens

# == 10) MAIN =================================================================

if __name__ == "__main__":
    # --- Engines ---
    eng_e, eng_m, eng_f = make_engines()

    # --- Rohdaten ---
    out_piv = load_unit_output(eng_e)
    ua_piv  = load_unavailability(eng_m)
    rd_h    = load_redispatch_flags(eng_m)

    # --- IC & Valid ---
    ic_est     = estimate_ic(out_piv)
    valid_wide = build_valid_wide(out_piv, ua_piv, rd_h)

    # --- Markt & Kosten ---
    market_df  = load_market_series(eng_e, eng_f)
    market_df  = add_unit_marginal_costs(market_df)

    # --- Aggregation (nur Valid) ---
    agg_output, agg_avail = build_aggregated_series(out_piv, ic_est, valid_wide)

    # --- Dispatch (heuristisch, UA/RD-aware) ---
    dispatch_wide = dispatch_all_units(market_df, ic_est, ua_piv, rd_h,
                                       startup_cost=STARTUP_COST_DEFAULT)
    modeled_wide = dispatch_wide["DispatchPower_MW"].reindex(columns=UNIT_IDS)
    actual_wide  = out_piv.reindex(columns=UNIT_IDS)

    # --- Gütemaße (MAE/Bias) ---
    metrics = metrics_per_unit(modeled_wide, actual_wide, valid_wide)
    print("\n=== Gütemaße je Unit (nur Valid-Stunden) ===")
    print(metrics.to_string(index=False))

    # --- Plot (aggregiert) mit/ohne REP ---
    plot_aggregated(
        agg_output=agg_output, agg_avail=agg_avail,
        modeled_wide=modeled_wide, valid_wide=valid_wide,
        market_df=market_df, start="2024-01-01", end="2024-01-31", show_rep=False
    )

    # --- Beispiele je Unit (Zeitserie + Sensitivität) ---
    for uid in UNIT_IDS:
        plot_unit_evaluation(
            uid=uid, plot_start="2024-01-01", plot_end="2024-01-31",
            startup_cost_per_mw=STARTUP_COST_DEFAULT,
            show_sensitivity=True, show_rep=False,
            cost_grid=np.arange(0, 201, 10)
        )

    # --- Klassifikation: per Unit (+ #Valid-Stunden) ---
    print("\n=== Klassifikationskennzahlen je Unit (nur Valid-Stunden) ===")
    rows = []
    for uid in UNIT_IDS:
        res = unit_classification_and_plots(
            uid, modeled_wide, actual_wide, valid_wide,
            threshold=ON_THRESHOLD_MW, start="2024-01-01", end="2024-12-31"
        )
        rows.append(res)
    df_cls_unit = pd.DataFrame(rows)
    cols_show = ["UnitName","valid_hours","hours_on_model","hours_on_actual",
                 "TP","FP","FN","TN","precision","recall","f1","accuracy"]
    print(df_cls_unit[cols_show].to_string(index=False))

    # --- Klassifikation: aggregiert (+ #Valid-Stunden) ---
    print("\n=== Klassifikation (aggregiert, nur Valid-Stunden) ===")
    agg_res = aggregated_classification_and_plots(
        modeled_wide, actual_wide, valid_wide,
        threshold_per_unit=ON_THRESHOLD_MW,
        start="2024-01-01", end="2024-12-31"
    )
    print(agg_res)

    # --- (Optional) Aggregierte Sensitivität Startup-Kosten ---
    cost_grid = np.arange(0, 201, 10)
    rows = []
    for c in cost_grid:
        dw   = dispatch_all_units(market_df, ic_est, ua_piv, rd_h, startup_cost=c)["DispatchPower_MW"]
        yhat = dw.where(valid_wide.eq(1), 0.0).sum(axis=1)   # nur Valid
        y    = agg_output
        mask = y.notna() & yhat.notna()
        diff = (yhat[mask] - y[mask]).astype(float)
        rows.append({"startup_cost_eur_per_MW": float(c),
                     "MAE_MW": float(diff.abs().mean()),
                     "Bias_MW": float(diff.mean())})

    df_sens_agg = pd.DataFrame(rows)
    print("\n=== Aggregierte Sensitivität (nur Valid) ===")
    print(df_sens_agg.head(10).to_string(index=False))

    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(df_sens_agg["startup_cost_eur_per_MW"], df_sens_agg["MAE_MW"],  marker="o", label="MAE (Aggregiert)")
    ax.plot(df_sens_agg["startup_cost_eur_per_MW"], df_sens_agg["Bias_MW"], marker="o", label="Bias (Aggregiert)")
    ax.set_xlabel("Startup-Kosten [€/MW]"); ax.set_ylabel("Fehlermaß [MW] (nur Valid)")
    ax.set_title("Aggregierte Sensitivität der Startup-Kosten")
    ax.grid(True, linestyle="--", alpha=0.5); ax.legend()
    plt.tight_layout(); plt.show()
