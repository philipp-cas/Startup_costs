"""Paired direct vs MSO transitions; reuse existing MSO and Irsching results."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from fixed_parameters import cost_inputs
from optimization import optimize_dispatch
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'results/base_transition_comparison_adder10_2024'

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    src = ROOT / 'results/fixed_parameters_2024'
    config = json.loads((src/'run_config.json').read_text(encoding='utf-8'))
    raw = pd.read_csv(src/'dispatch_2024.csv')
    raw['timestamp_utc'] = pd.to_datetime(raw.timestamp_utc, utc=True)
    fuel = pd.read_csv(src/'cost_inputs_2024.csv')
    fuel['timestamp_utc'] = pd.to_datetime(fuel.timestamp_utc, utc=True)
    mso = pd.read_csv(ROOT/'results/online_adder_transfer_2024/metrics.csv')
    old = pd.read_csv(ROOT/'results/additional_parameters_irsching4_2024/results.csv')
    rows = []
    for unit in config['resolved_units']:
        uid, K = unit['unit_id'], unit['nominal_capacity_mw']
        base = raw.loc[raw.unit_id.eq(uid) & raw.variant.eq('with_startup')].set_index('timestamp_utc').sort_index()
        thermal = fuel.loc[fuel.unit_id.eq(uid)].set_index('timestamp_utc').sort_index().thermal_cost_eur_per_mwh
        assert thermal.index.equals(base.index)
        costs = cost_inputs(thermal, {**unit, 'efficiency_full': .6, 'efficiency_minimum': .5,
                            'minimum_load_mw': .3*K}, {**config['parameters'], 'startup_full_load_hours': .5})
        for adder in [10.]:
            kwargs = dict(marginal_cost=costs.marginal_cost_eur_per_mwh,
                    no_load_cost=costs.no_load_cost_eur_per_hour+adder*K,
                    nominal_capacity_mw=K, minimum_load_mw=.3*K,
                    startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
                    available_capacity=base.available_capacity_mw,
                    initial_online=config['parameters']['initial_online'],
                    terminal_value_offline_eur=config['terminal_values'][0],
                    terminal_value_online_eur=config['terminal_values'][1])
            ref = mso.loc[mso.unit_id.eq(uid) & mso.online_adder.eq(adder)]
            if len(ref) == 1:
                constrained = ref.iloc[0].to_dict()
            else:
                result_mso = optimize_mso_transitions(base.price_eur_per_mwh, **kwargs)
                constrained = score(base.generation_mw, result_mso.dispatch, base.valid_for_evaluation.astype(bool), K)
            cached = old.loc[old.family.eq('online_cost') & old['mode'].eq('unrestricted') &
                             old.startup_hours.eq(.5) & old.online_adder.eq(adder) & old.eta_min.eq(.5)]
            if uid == '11WD2IRG4000061X' and len(cached) == 1:
                direct = cached.iloc[0].to_dict()
                source = 'existing Irsching sensitivity'
            else:
                result = optimize_dispatch(base.price_eur_per_mwh,
                    marginal_cost=costs.marginal_cost_eur_per_mwh,
                    no_load_cost=costs.no_load_cost_eur_per_hour+adder*K,
                    nominal_capacity_mw=K, minimum_load_mw=.3*K,
                    startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
                    available_capacity=base.available_capacity_mw,
                    initial_online=config['parameters']['initial_online'],
                    terminal_value_offline_eur=config['terminal_values'][0],
                    terminal_value_online_eur=config['terminal_values'][1])
                direct = score(base.generation_mw, result.dispatch, base.valid_for_evaluation.astype(bool), K)
                source = 'new optimization'
            for key in ['n_valid_hours', 'observed_online_hours', 'observed_starts']:
                assert direct[key] == constrained[key]
            assert direct['profit_eur_per_mw_capacity_full_year']+1e-6 >= constrained['profit_eur_per_mw_capacity_full_year']
            row = dict(unit_id=uid, unit_name=unit['name'], online_adder=adder, direct_source=source)
            for key in ['n_valid_hours', 'observed_online_hours', 'observed_starts']:
                row[key] = direct[key]
            for key in ['mae_mw', 'modeled_online_hours', 'modeled_starts', 'starts_same_hour', 'false_online_hours', 'false_offline_hours']:
                row[key+'_direct'] = direct[key]
                row[key+'_mso'] = constrained[key]
            row['mae_reduction_mw'] = direct['mae_mw']-constrained['mae_mw']
            row['mae_reduction_percent'] = 100*row['mae_reduction_mw']/direct['mae_mw']
            rows.append(row)
            pd.DataFrame(rows).to_csv(OUT/'comparison.csv', index=False)
            print(unit['name'], adder, 'direct', round(direct['mae_mw'], 3), 'MSO', round(constrained['mae_mw'], 3), flush=True)
    table = pd.DataFrame(rows)
    fig, axis = plt.subplots(figsize=(10, 5.8))
    axes = [axis]
    fig.subplots_adjust(left=.22, right=.98, bottom=.19, top=.79)
    for ax, adder in zip(axes, [10.]):
        t = table.loc[table.online_adder.eq(adder)]
        y = np.arange(len(t))
        ax.barh(y-.17, t.mae_mw_direct, height=.32, label='Direkter Start/Stopp', color='#8796a5')
        ax.barh(y+.17, t.mae_mw_mso, height=.32, label='Start/Stopp über MSO', color='#287e77')
        ax.set_yticks(y, t.unit_name.str.replace('Block ', '', regex=False))
        for i, (_, r) in enumerate(t.iterrows()):
            ax.text(max(r.mae_mw_direct, r.mae_mw_mso)+3, i,
                    f'{r.mae_reduction_percent:+.1f} %', va='center', fontsize=9)
        ax.set_xlim(0, max(t.mae_mw_direct.max(), t.mae_mw_mso.max())*1.27)
        ax.set_title('+10 €/MW Kapazität und An-Stunde')
        ax.set_xlabel('MAE [MW]')
        ax.grid(axis='x', alpha=.18)
        ax.spines[['top','right']].set_visible(False)
    axes[0].invert_yaxis()
    fig.legend(*axes[0].get_legend_handles_labels(), loc='upper center', bbox_to_anchor=(.6,.93), ncol=2, frameon=False)
    fig.suptitle('Start/Stopp über Mindestlast · Vergleich bei identischen Kosten', fontsize=14)
    fig.text(.5,.035,'2024 · Wirkungsgrade 60/50 % · MSO 30 % · Startkosten 0,5 Volllaststunden\n'
             'Identische Bewertungsstunden je Anlage · Prozentangaben: MAE-Reduktion gegenüber direkten Übergängen', ha='center', fontsize=9)
    fig.savefig(OUT/'transition_comparison.jpg', dpi=200, pil_kwargs={'quality':95})
    plt.close(fig)
    print(table.to_string(index=False))

if __name__ == '__main__':
    main()
