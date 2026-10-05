"""Seven-plant paired comparison: zero vs 0.8 full-load hours of start costs."""
import hashlib
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from fixed_parameters import cost_inputs
from observations import INDEX_2024
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

ROOT = Path(__file__).resolve().parent
OUT = ROOT/'results/main_startup_comparison_2024'

def episode_lengths(q, valid):
    """Only ON episodes bounded by valid OFF hours, never spanning mask gaps."""
    on = q.ge(10).to_numpy()
    ok = valid.to_numpy()
    lengths = []
    start = None
    for t in range(len(on)):
        if not ok[t]:
            start = None
        elif on[t]:
            if t > 0 and ok[t-1] and not on[t-1]:
                start = t
        elif start is not None:
            lengths.append(t-start)
            start = None
    return lengths

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    src = ROOT/'results/fixed_parameters_2024'
    paths = [src/n for n in ['run_config.json','dispatch_2024.csv','cost_inputs_2024.csv']]
    paths += [ROOT/n for n in ['fixed_parameters.py','ramp_optimization.py','optimization.py','sensitivity_irsching4_2024.py',Path(__file__).name]]
    hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    config = json.loads((src/'run_config.json').read_text(encoding='utf-8'))
    raw = pd.read_csv(src/'dispatch_2024.csv')
    raw['timestamp_utc'] = pd.to_datetime(raw.timestamp_utc, utc=True)
    fuel = pd.read_csv(src/'cost_inputs_2024.csv')
    fuel['timestamp_utc'] = pd.to_datetime(fuel.timestamp_utc, utc=True)
    rows, hourly = [], []
    for unit in config['resolved_units']:
        uid, K = unit['unit_id'], unit['nominal_capacity_mw']
        base = raw.loc[raw.unit_id.eq(uid) & raw.variant.eq('with_startup')].set_index('timestamp_utc').sort_index()
        pd.testing.assert_index_equal(base.index, INDEX_2024, check_names=False)
        assert base.valid_for_evaluation.notna().all() and base.valid_for_evaluation.isin([True,False]).all()
        valid = base.valid_for_evaluation.astype(bool)
        thermal = fuel.loc[fuel.unit_id.eq(uid)].set_index('timestamp_utc').sort_index().thermal_cost_eur_per_mwh
        assert thermal.index.equals(base.index)
        costs = cost_inputs(thermal, {**unit,'efficiency_full':.6,'efficiency_minimum':.5,'minimum_load_mw':.3*K},
                            {**config['parameters'],'startup_full_load_hours':.8})
        results = {}
        for s in [0., .8]:
            result = optimize_mso_transitions(base.price_eur_per_mwh,
                marginal_cost=costs.marginal_cost_eur_per_mwh,
                no_load_cost=costs.no_load_cost_eur_per_hour+10*K,
                nominal_capacity_mw=K, minimum_load_mw=.3*K,
                startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw*(s/.8),
                available_capacity=base.available_capacity_mw,
                initial_online=config['parameters']['initial_online'],
                terminal_value_offline_eur=config['terminal_values'][0],
                terminal_value_online_eur=config['terminal_values'][1])
            d = result.dispatch
            assert (d.power_mw >= -1e-8).all()
            assert (d.power_mw <= base.available_capacity_mw+1e-8).all()
            row = dict(unit_id=uid,unit_name=unit['name'],capacity_mw=K,startup_hours=s,
                       **score(base.generation_mw,d,valid,K))
            row['start_precision'] = row['starts_same_hour']/row['modeled_starts'] if row['modeled_starts'] else 0.
            row['start_recall'] = row['starts_same_hour']/row['observed_starts'] if row['observed_starts'] else 0.
            row['start_f1'] = 2*row['starts_same_hour']/(row['modeled_starts']+row['observed_starts'])
            for label,q in [('observed',base.generation_mw),('modeled',d.power_mw)]:
                lengths = episode_lengths(q,valid)
                row[label+'_complete_episodes'] = len(lengths)
                row[label+'_median_episode_hours'] = float(np.median(lengths)) if lengths else None
            rows.append(row)
            results[s] = d
            hourly.append(d.assign(unit_id=uid,startup_hours=s,generation_mw=base.generation_mw,valid_for_evaluation=valid))
            pd.DataFrame(rows).to_csv(OUT/'metrics.csv',index=False)
            print(unit['name'],s, {k:row[k] for k in ['mae_mw','modeled_starts','starts_same_hour','modeled_online_hours']},flush=True)
        # Evaluate both schedules under each objective: each optimizer must win under its own costs.
        charge = costs.prescribed_startup_cost_eur_per_mw*K
        assert results[0.].profit_eur.sum()+1e-5 >= (results[.8].profit_eur+charge*results[.8].start).sum()
        assert results[.8].profit_eur.sum()+1e-5 >= (results[0.].profit_eur-charge*results[0.].start).sum()
    metrics = pd.DataFrame(rows)
    pd.concat(hourly).to_csv(OUT/'dispatch_2024.csv.gz',index_label='timestamp_utc',compression='gzip')
    summaries = []
    for s,g in metrics.groupby('startup_hours'):
        summaries.append(dict(startup_hours=s,unit_hours=int(g.n_valid_hours.sum()),
            equal_unit_mean_mae_percent_capacity=float(g.mae_percent_capacity.mean()),
            pooled_unit_hour_mae_mw=float(np.average(g.mae_mw,weights=g.n_valid_hours)),
            observed_starts=int(g.observed_starts.sum()),modeled_starts=int(g.modeled_starts.sum()),
            starts_same_hour=int(g.starts_same_hour.sum()),
            pooled_start_f1=float(2*g.starts_same_hour.sum()/(g.observed_starts.sum()+g.modeled_starts.sum())),
            sum_absolute_start_count_error=int((g.modeled_starts-g.observed_starts).abs().sum()),
            observed_online_hours=int(g.observed_online_hours.sum()),modeled_online_hours=int(g.modeled_online_hours.sum())))
    pd.DataFrame(summaries).to_csv(OUT/'summary.csv',index=False)
    settings = dict(year=2024,efficiency_full=.6,efficiency_minimum=.5,mso=.3,pmax_fraction=1.,
        startup_hours=[0,.8],online_adder_eur_per_mw_capacity_hour=10,transition='startup_shutdown_mso',
        horizon='full year perfect foresight; original initial and terminal conditions',
        startup_basis='Full-load fuel/CO2 plus original variable O&M; excludes added online cost',
        evaluation='Saved primary masks; >=10MW online; starts only across adjacent valid hours',
        episode_metric='Complete ON episodes bounded by valid OFF hours only; excludes censored episodes',
        interpretation='Conditional descriptive comparison; operating assumptions informed by 2024 exploration, not out-of-sample validation',
        source_sha256=hashes)
    (OUT/'settings.json').write_text(json.dumps(settings,indent=2),encoding='utf-8')
    a = metrics.loc[metrics.startup_hours.eq(0)].reset_index(drop=True)
    b = metrics.loc[metrics.startup_hours.eq(.8)].reset_index(drop=True)
    assert a.unit_id.equals(b.unit_id)
    fig, axes = plt.subplots(1,3,figsize=(16,6.4))
    fig.subplots_adjust(left=.13,right=.99,bottom=.18,top=.79,wspace=.22)
    y = np.arange(len(a))
    specs = [('mae_percent_capacity','MAE [% installierter Leistung]',None),
             ('modeled_starts','Starts','observed_starts'),
             ('modeled_online_hours','An-Stunden','observed_online_hours')]
    for ax,(key,label,obs) in zip(axes,specs):
        ax.barh(y-.18,a[key],height=.32,color='#8796a5',label='Ohne Startkosten')
        ax.barh(y+.18,b[key],height=.32,color='#287e77',label='Startkosten: 0,8 Volllaststunden')
        if obs:
            ax.scatter(a[obs],y,marker='|',s=230,color='#222',linewidths=2.2,label='Beobachtet',zorder=4)
        else:
            for i in y:
                reduction=100*(a.loc[i,key]-b.loc[i,key])/a.loc[i,key]
                ax.text(max(a.loc[i,key],b.loc[i,key])+.3,i,f'{reduction:+.1f} %',va='center',fontsize=9)
        ax.set_yticks(y,a.unit_name.str.replace('Block ','',regex=False) if ax is axes[0] else ['']*len(y))
        ax.invert_yaxis()
        ax.set_xlabel(label)
        ax.set_xlim(0,max(a[key].max(),b[key].max(),a[obs].max() if obs else 0)*(1.3 if not obs else 1.08))
        ax.grid(axis='x',alpha=.18)
        ax.spines[['top','right']].set_visible(False)
    fig.suptitle('Beitrag der Startkosten · Sieben Anlagen · 2024',fontsize=17)
    fig.legend(*axes[1].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.56,.925),ncol=3,frameon=False)
    fig.text(.55,.035,'Wirkungsgrade 60/50 % · MSO 30 % · Start/Stopp über MSO · +10 €/MW Kapazität und An-Stunde\n'
             'Identische Bewertungsstunden je Anlage · Prozentangaben links: MAE-Reduktion durch Startkosten',ha='center',fontsize=10)
    fig.savefig(OUT/'startup_contribution.png',dpi=200)
    plt.close(fig)
    comparison = a[['unit_name','n_valid_hours','observed_starts','observed_online_hours']].copy()
    for key in ['mae_mw','modeled_starts','starts_same_hour','modeled_online_hours','start_f1','modeled_median_episode_hours']:
        comparison[key+'_s0']=a[key]
        comparison[key+'_s08']=b[key]
    comparison['mae_reduction_percent']=100*(a.mae_mw-b.mae_mw)/a.mae_mw
    comparison.to_csv(OUT/'comparison.csv',index=False)
    print(comparison.to_string(index=False))
    print(pd.DataFrame(summaries).to_string(index=False))

if __name__ == '__main__':
    main()
