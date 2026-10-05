"""Small paired exploration across seven plants; reuse compatible prior runs."""
import hashlib
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from main_startup_comparison_2024 import ROOT
from fixed_parameters import cost_inputs
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

OUT=ROOT/'results/explore_startup_effect_2024'
DESIGNS=[('online6',.6,.5,6.,0.,'Online +6 €'),('online10',.6,.5,10.,0.,'Online +10 €'),
         ('online12',.6,.5,12.,0.,'Online +12 €'),('eta56',.56,.46,0.,0.,'Wirkungsgrad 56/46 %'),
         ('eta54',.54,.44,0.,0.,'Wirkungsgrad 54/44 %'),('variable15',.6,.5,0.,15.,'Variabel +15 €/MWh')]
STARTS=[0.,.3,.5,.8]

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    src=ROOT/'results/fixed_parameters_2024'
    config=json.loads((src/'run_config.json').read_text(encoding='utf-8'))
    raw=pd.read_csv(src/'dispatch_2024.csv')
    raw['timestamp_utc']=pd.to_datetime(raw.timestamp_utc,utc=True)
    fuel=pd.read_csv(src/'cost_inputs_2024.csv')
    fuel['timestamp_utc']=pd.to_datetime(fuel.timestamp_utc,utc=True)
    sources=[ROOT/'results'/p for p in ['heatmaps_mso_startup_2024/metrics.csv',
        'online_adder_transfer_2024/metrics.csv','main_startup_comparison_2024/metrics.csv']]
    prior=[]
    for p in sources:
        d=pd.read_csv(p)
        if p.parent.name=='main_startup_comparison_2024':
            d=d.assign(online_adder=10.,mso_percent=30)
        prior.append(d.loc[d.mso_percent.eq(30)])
    old=pd.concat(prior,ignore_index=True)
    paths=[src/'run_config.json',src/'dispatch_2024.csv',src/'cost_inputs_2024.csv',ROOT/'ramp_optimization.py',ROOT/'fixed_parameters.py']+sources
    fingerprint={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    cachefile=OUT/'cache.json'
    cache=json.loads(cachefile.read_text(encoding='utf-8')) if cachefile.exists() else {}
    if cache.get('fingerprint')!=fingerprint:
        cache=dict(fingerprint=fingerprint,rows={})
    rows=[]
    newruns=0
    for unit in config['resolved_units']:
        uid,K=unit['unit_id'],unit['nominal_capacity_mw']
        base=raw.loc[raw.unit_id.eq(uid)&raw.variant.eq('with_startup')].set_index('timestamp_utc').sort_index()
        thermal=fuel.loc[fuel.unit_id.eq(uid)].set_index('timestamp_utc').sort_index().thermal_cost_eur_per_mwh
        assert thermal.index.equals(base.index)
        valid=base.valid_for_evaluation.astype(bool)
        for name,ef,em,adder,var,label in DESIGNS:
            costs=cost_inputs(thermal,{**unit,'efficiency_full':ef,'efficiency_minimum':em,'minimum_load_mw':.3*K},
                              {**config['parameters'],'startup_full_load_hours':1.})
            for s in STARTS:
                key=f'{uid}_{name}_{s}'
                if key not in cache['rows']:
                    known=old.loc[old.unit_id.eq(uid)&old.online_adder.eq(adder)&old.startup_hours.eq(s)] if name.startswith('online') else old.iloc[:0]
                    if len(known):
                        m=known.iloc[-1].to_dict()
                        origin='prior_result'
                    else:
                        result=optimize_mso_transitions(base.price_eur_per_mwh,
                            marginal_cost=costs.marginal_cost_eur_per_mwh+var,
                            no_load_cost=costs.no_load_cost_eur_per_hour+adder*K,
                            nominal_capacity_mw=K,minimum_load_mw=.3*K,
                            startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw*s,
                            available_capacity=base.available_capacity_mw,initial_online=config['parameters']['initial_online'],
                            terminal_value_offline_eur=config['terminal_values'][0],terminal_value_online_eur=config['terminal_values'][1])
                        d=result.dispatch
                        assert (d.power_mw<=base.available_capacity_mw+1e-8).all()
                        m=score(base.generation_mw,d,valid,K)
                        origin='new_run'
                        newruns+=1
                    assert m['n_valid_hours']==int(valid.sum())
                    metric_keys=[k for k in m if k in
                        ['n_valid_hours','observed_online_hours','modeled_online_hours','observed_starts','modeled_starts','starts_same_hour',
                         'mae_mw','mae_percent_capacity','false_online_hours','false_offline_hours','profit_eur_per_mw_capacity_full_year']]
                    row=dict(unit_id=uid,unit_name=unit['name'],capacity_mw=K,design=name,label=label,
                             efficiency_full=ef,efficiency_minimum=em,online_adder=adder,variable_adder=var,startup_hours=s,
                             origin=origin,**{k:m[k] for k in metric_keys})
                    cache['rows'][key]=row
                    cachefile.write_text(json.dumps(cache,indent=2),encoding='utf-8')
                rows.append(cache['rows'][key])
            print(unit['name'],name,'completed; new runs',newruns,flush=True)
    metrics=pd.DataFrame(rows)
    metrics.to_csv(OUT/'metrics.csv',index=False)
    summaries=[]
    for (name,s),g in metrics.groupby(['design','startup_hours'],sort=False):
        n=metrics.loc[metrics.design.eq(name)&metrics.startup_hours.eq(0)].set_index('unit_id').loc[g.unit_id]
        summaries.append(dict(design=name,label=g.label.iloc[0],startup_hours=s,
            mean_normalized_mae=float(g.mae_percent_capacity.mean()),
            pooled_mae_mw=float(np.average(g.mae_mw,weights=g.n_valid_hours)),
            mean_delta_mae_points=float(g.mae_percent_capacity.mean()-n.mae_percent_capacity.mean()),
            improved_units=int((g.mae_mw.to_numpy()<n.mae_mw.to_numpy()-1e-8).sum()),
            starts=int(g.modeled_starts.sum()),observed_starts=int(g.observed_starts.sum()),matched_starts=int(g.starts_same_hour.sum()),
            precision=float(g.starts_same_hour.sum()/g.modeled_starts.sum()),recall=float(g.starts_same_hour.sum()/g.observed_starts.sum()),
            start_f1=float(2*g.starts_same_hour.sum()/(g.modeled_starts.sum()+g.observed_starts.sum())),
            absolute_start_count_error=int((g.modeled_starts-g.observed_starts).abs().sum()),
            online_hours=int(g.modeled_online_hours.sum()),observed_online_hours=int(g.observed_online_hours.sum())))
    summary=pd.DataFrame(summaries)
    summary.to_csv(OUT/'summary.csv',index=False)
    for _,g in metrics.groupby(['unit_id','design']):
        p=g.sort_values('startup_hours').profit_eur_per_mw_capacity_full_year.to_numpy()
        assert (np.diff(p)<=1e-6).all()
    settings=dict(designs=DESIGNS,startup_hours=STARTS,new_runs_this_execution=newruns,total_cases=len(metrics),
        fixed='MSO 30%; nominal Pmax; start/stop via MSO; original primary masks; full-year perfect foresight',
        startup_basis='Full-load fuel/CO2 + original VOM at scenario efficiency; added online and variable costs excluded',
        interpretation='Exploratory in-sample sensitivity, not independent validation; equal plant weights in normalized MAE',fingerprint=fingerprint)
    (OUT/'settings.json').write_text(json.dumps(settings,indent=2),encoding='utf-8')
    plot(summary)
    print(summary.to_string(index=False))

def plot(summary):
    order=[d[0] for d in DESIGNS]
    labels=[d[-1] for d in DESIGNS]
    fig,axes=plt.subplots(1,2,figsize=(13.5,6.3))
    fig.subplots_adjust(left=.2,right=.94,bottom=.23,top=.8,wspace=.4)
    specs=[('mean_normalized_mae','Gesamter Erzeugungsfehler','MAE [% Kapazität]','YlOrRd'),
           ('mean_delta_mae_points','Veränderung gegenüber S = 0','MAE-Differenz [Prozentpunkte]','RdBu_r')]
    for ax,(col,title,barlabel,cmap) in zip(axes,specs):
        z=summary.pivot(index='design',columns='startup_hours',values=col).loc[order,STARTS].to_numpy()
        kwargs={'vmin':-max(abs(z.min()),abs(z.max())),'vmax':max(abs(z.min()),abs(z.max()))} if col.startswith('mean_delta') else {}
        im=ax.imshow(z,aspect='auto',cmap=cmap,**kwargs)
        ax.set_xticks(range(4),['0','0,3','0,5','0,8'])
        ax.set_yticks(range(6),labels if ax is axes[0] else ['']*6)
        ax.set_xlabel('Startkosten [Volllaststunden]')
        ax.set_title(title)
        for (i,j),v in np.ndenumerate(z):
            rgb=im.cmap(im.norm(v))[:3]
            ax.text(j,i,f'{v:+.2f}' if col.startswith('mean_delta') else f'{v:.2f}',ha='center',va='center',color='white' if np.mean(rgb)<.5 else '#222')
        fig.colorbar(im,ax=ax,shrink=.85,label=barlabel)
    fig.suptitle('Startkosten und alternative Betriebskostenannahmen · Sieben Anlagen',fontsize=15)
    fig.text(.55,.055,'2024 · Gleiche Gewichtung der sieben Anlagen · MSO 30 % · Start/Stopp über MSO\n'
             'Online-Aufschlag: €/MW Kapazität und An-Stunde · Wirkungsgradvarianten ohne Zusatzkosten\n'
             'Andere Varianten: Wirkungsgrade 60/50 % · Jeweils identische Annahmen im Vergleich mit S = 0',ha='center',fontsize=9)
    fig.savefig(OUT/'01_cost_startup_sensitivity.png',dpi=200)
    plt.close(fig)
    fig,axes=plt.subplots(1,3,figsize=(15,5.8))
    fig.subplots_adjust(left=.07,right=.98,bottom=.3,top=.83,wspace=.28)
    colors=plt.cm.tab10(np.arange(6))
    for (name,*_,label),c in zip(DESIGNS,colors):
        d=summary.loc[summary.design.eq(name)].sort_values('startup_hours')
        for ax,key in zip(axes,['mean_normalized_mae','starts','start_f1']):
            ax.plot(d.startup_hours,d[key],marker='o',color=c,label=label)
    axes[1].axhline(654,color='#222',ls='--',label='Beobachtet: 654 Starts')
    for ax,label in zip(axes,['MAE [% Kapazität], Anlagenmittel','Summe modellierter Starts','F1 der stundengenauen Starts']):
        ax.set_xlabel('Startkosten [Volllaststunden]')
        ax.set_ylabel(label)
        ax.set_xticks(STARTS)
        ax.grid(alpha=.18)
        ax.spines[['top','right']].set_visible(False)
    fig.suptitle('Verbessern sich Erzeugung und Startentscheidungen gemeinsam?',fontsize=15)
    fig.legend(*axes[1].get_legend_handles_labels(),loc='lower center',bbox_to_anchor=(.52,.015),ncol=4,frameon=False,fontsize=9)
    fig.savefig(OUT/'02_generation_and_starts.png',dpi=200)
    plt.close(fig)

if __name__=='__main__':
    main()
