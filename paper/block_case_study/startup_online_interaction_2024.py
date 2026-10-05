"""Isolate startup-cost effects at zero and ten EUR/MW/ON-hour adders."""
import json
import hashlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from main_startup_comparison_2024 import ROOT, episode_lengths
from fixed_parameters import cost_inputs
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

OUT=ROOT/'results/startup_online_interaction_2024'

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    src=ROOT/'results/fixed_parameters_2024'
    config=json.loads((src/'run_config.json').read_text(encoding='utf-8'))
    raw=pd.read_csv(src/'dispatch_2024.csv')
    raw['timestamp_utc']=pd.to_datetime(raw.timestamp_utc,utc=True)
    fuel=pd.read_csv(src/'cost_inputs_2024.csv')
    fuel['timestamp_utc']=pd.to_datetime(fuel.timestamp_utc,utc=True)
    previous=pd.read_csv(ROOT/'results/main_startup_comparison_2024/metrics.csv').assign(online_adder=10.)
    heat=pd.read_csv(ROOT/'results/heatmaps_mso_startup_2024/metrics.csv')
    zero=heat.loc[heat.online_adder.eq(0)&heat.startup_hours.eq(0)&heat.mso_percent.eq(30)].copy()
    zero['capacity_mw']=zero.nominal_capacity_mw
    assert len(zero)==7 and len(previous)==14
    rows=zero.to_dict('records')+previous.to_dict('records')
    for unit in config['resolved_units']:
        uid,K=unit['unit_id'],unit['nominal_capacity_mw']
        base=raw.loc[raw.unit_id.eq(uid)&raw.variant.eq('with_startup')].set_index('timestamp_utc').sort_index()
        thermal=fuel.loc[fuel.unit_id.eq(uid)].set_index('timestamp_utc').sort_index().thermal_cost_eur_per_mwh
        assert thermal.index.equals(base.index)
        costs=cost_inputs(thermal,{**unit,'efficiency_full':.6,'efficiency_minimum':.5,'minimum_load_mw':.3*K},
                          {**config['parameters'],'startup_full_load_hours':.8})
        result=optimize_mso_transitions(base.price_eur_per_mwh,marginal_cost=costs.marginal_cost_eur_per_mwh,
            no_load_cost=costs.no_load_cost_eur_per_hour,nominal_capacity_mw=K,minimum_load_mw=.3*K,
            startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,available_capacity=base.available_capacity_mw,
            initial_online=config['parameters']['initial_online'],terminal_value_offline_eur=config['terminal_values'][0],
            terminal_value_online_eur=config['terminal_values'][1])
        d=result.dispatch
        row=dict(unit_id=uid,unit_name=unit['name'],capacity_mw=K,startup_hours=.8,online_adder=0.,
                 **score(base.generation_mw,d,base.valid_for_evaluation.astype(bool),K))
        ref=zero.loc[zero.unit_id.eq(uid)].iloc[0]
        for key in ['n_valid_hours','observed_starts','observed_online_hours']:
            assert row[key]==ref[key]
        assert (d.power_mw<=base.available_capacity_mw+1e-8).all()
        charge=costs.prescribed_startup_cost_eur_per_mw*K
        assert ref.profit_eur_per_mw_capacity_full_year*K+1e-5 >= (d.profit_eur+charge*d.start).sum()
        assert row['profit_eur_per_mw_capacity_full_year']+1e-6>=previous.loc[previous.unit_id.eq(uid)&previous.startup_hours.eq(.8),'profit_eur_per_mw_capacity_full_year'].iloc[0]
        rows.append(row)
        print(unit['name'],round(ref.mae_mw,3),'->',round(row['mae_mw'],3),flush=True)
    metrics=pd.DataFrame(rows)
    metrics['start_precision']=metrics.starts_same_hour/metrics.modeled_starts
    metrics['start_recall']=metrics.starts_same_hour/metrics.observed_starts
    metrics.to_csv(OUT/'metrics.csv',index=False)
    summary=[]
    comparisons=[]
    for (adder,s),g in metrics.groupby(['online_adder','startup_hours']):
        summary.append(dict(online_adder=adder,startup_hours=s,unit_hours=int(g.n_valid_hours.sum()),
            pooled_mae_mw=float(np.average(g.mae_mw,weights=g.n_valid_hours)),
            equal_unit_mean_mae_percent_capacity=float(g.mae_percent_capacity.mean()),
            starts=int(g.modeled_starts.sum()),observed_starts=int(g.observed_starts.sum()),
            online_hours=int(g.modeled_online_hours.sum()),observed_online_hours=int(g.observed_online_hours.sum()),
            matched_starts=int(g.starts_same_hour.sum())))
    for (uid,adder),g in metrics.groupby(['unit_id','online_adder'],sort=False):
        d=g.set_index('startup_hours')
        assert len(d)==2
        comparisons.append(dict(unit_id=uid,unit_name=d.iloc[0].unit_name,online_adder=adder,
            mae_without=d.loc[0,'mae_mw'],mae_with=d.loc[.8,'mae_mw'],
            reduction_percent=100*(1-d.loc[.8,'mae_mw']/d.loc[0,'mae_mw'])))
    comp=pd.DataFrame(comparisons)
    comp.to_csv(OUT/'comparison.csv',index=False)
    pd.DataFrame(summary).to_csv(OUT/'summary.csv',index=False)
    fig,axes=plt.subplots(1,2,figsize=(13,6.5),sharey=True)
    fig.subplots_adjust(left=.18,right=.98,bottom=.2,top=.78,wspace=.15)
    order=[u['unit_id'] for u in config['resolved_units']]
    y=np.arange(7)
    maxval=metrics.mae_percent_capacity.max()*1.25
    for ax,adder in zip(axes,[0.,10.]):
        a=metrics.loc[metrics.online_adder.eq(adder)&metrics.startup_hours.eq(0)].set_index('unit_id').loc[order]
        b=metrics.loc[metrics.online_adder.eq(adder)&metrics.startup_hours.eq(.8)].set_index('unit_id').loc[order]
        ax.barh(y-.17,a.mae_percent_capacity,height=.31,color='#8796a5',label='Ohne Startkosten')
        ax.barh(y+.17,b.mae_percent_capacity,height=.31,color='#287e77',label='Startkosten: 0,8 Volllaststunden')
        for i in y:
            reduction=100*(1-b.iloc[i].mae_mw/a.iloc[i].mae_mw)
            ax.text(max(a.iloc[i].mae_percent_capacity,b.iloc[i].mae_percent_capacity)+.4,i,f'{reduction:+.1f} %',va='center',fontsize=9)
        ax.set_yticks(y,a.unit_name.str.replace('Block ','',regex=False))
        ax.set_title(f'Zusätzliche Onlinekosten: {adder:g} €/MW/An-h')
        ax.set_xlabel('MAE [% installierter Leistung]')
        ax.set_xlim(0,maxval)
        ax.grid(axis='x',alpha=.18)
        ax.spines[['top','right']].set_visible(False)
    axes[0].invert_yaxis()
    fig.suptitle('Wie hängt der Beitrag der Startkosten von den Onlinekosten ab?',fontsize=15)
    fig.legend(*axes[0].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.58,.93),ncol=2,frameon=False)
    fig.text(.55,.055,'2024 · Wirkungsgrade 60/50 % · MSO 30 % · Start/Stopp über MSO\n'
             'Identische Bewertungsstunden · Prozentangaben: MAE-Reduktion durch Startkosten\n'
             '0 € Zusatzkosten: Der ursprüngliche Kostenbestandteil B bleibt erhalten.',ha='center',fontsize=9)
    fig.savefig(OUT/'startup_online_interaction.png',dpi=200)
    plt.close(fig)
    settings=dict(new_runs=7,reused_runs=21,efficiency_full=.6,efficiency_minimum=.5,mso=.3,
        startup_hours=[0,.8],online_adders=[0,10],transition='startup_shutdown_mso',
        source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in
            [src/'run_config.json',src/'dispatch_2024.csv',src/'cost_inputs_2024.csv',
             ROOT/'results/main_startup_comparison_2024/metrics.csv',ROOT/'results/heatmaps_mso_startup_2024/metrics.csv']})
    (OUT/'settings.json').write_text(json.dumps(settings,indent=2),encoding='utf-8')
    print(comp.to_string(index=False))
    print(pd.DataFrame(summary).to_string(index=False))

if __name__=='__main__':
    main()
