"""Nine shared parameter sets, seven plants; equal-plant aggregate heatmaps."""
import hashlib
import json
import argparse
import io
import time
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from main_startup_comparison_2024 import ROOT
from fixed_parameters import cost_inputs
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

OUT=ROOT/'results/seven_units_small_grid_2024'

def main():
    global OUT
    parser=argparse.ArgumentParser()
    parser.add_argument('--eta58-mso40',action='store_true')
    parser.add_argument('--plot-only',action='store_true')
    args=parser.parse_args()
    custom=args.eta58_mso40
    ef,em,mso,starts=(.58,.40,.40,[0.,1.,3.]) if custom else (.6,.5,.3,[0.,.5,1.])
    if custom:
        OUT=ROOT/'results/seven_units_eta58_40_mso40_2024'
    OUT.mkdir(parents=True,exist_ok=True)
    if args.plot_only:
        plot(pd.read_csv(OUT/'summary.csv'),ef,em,mso,starts)
        return
    src=ROOT/'results/fixed_parameters_2024'
    cfg=json.loads((src/'run_config.json').read_text(encoding='utf-8'))
    files=[ROOT/'results'/p for p in ['heatmaps_mso_startup_2024/metrics.csv',
           'explore_startup_effect_2024/metrics.csv','irsching4_small_grid_2024/metrics.csv']]
    heat=pd.read_csv(files[0]); heat=heat.loc[heat.mso_percent.eq(30)]
    exp=pd.read_csv(files[1]); exp=exp.loc[exp.design.isin(['online6','online10','online12'])]
    small=pd.read_csv(files[2]).assign(unit_id='11WD2IRG4000061X')
    prior=pd.concat([heat,exp,small],ignore_index=True)
    if custom:
        prior=prior.iloc[:0]  # Earlier results use different efficiencies and MSO.
    raw=pd.read_csv(src/'dispatch_2024.csv')
    raw['timestamp_utc']=pd.to_datetime(raw.timestamp_utc,utc=True)
    fuel=pd.read_csv(src/'cost_inputs_2024.csv')
    fuel['timestamp_utc']=pd.to_datetime(fuel.timestamp_utc,utc=True)
    rows=[]; new_runs=0
    for unit in cfg['resolved_units']:
        uid,K=unit['unit_id'],unit['nominal_capacity_mw']
        base=raw.loc[raw.unit_id.eq(uid)&raw.variant.eq('with_startup')].set_index('timestamp_utc').sort_index()
        thermal=fuel.loc[fuel.unit_id.eq(uid)].set_index('timestamp_utc').sort_index().thermal_cost_eur_per_mwh
        assert thermal.index.equals(base.index)
        costs=cost_inputs(thermal,{**unit,'efficiency_full':ef,'efficiency_minimum':em,'minimum_load_mw':mso*K},
                          {**cfg['parameters'],'startup_full_load_hours':1.})
        np.testing.assert_allclose(costs.marginal_cost_eur_per_mwh*K+costs.no_load_cost_eur_per_hour,costs.full_load_cost_eur_per_hour)
        np.testing.assert_allclose(costs.marginal_cost_eur_per_mwh*mso*K+costs.no_load_cost_eur_per_hour,costs.minimum_load_cost_eur_per_hour)
        for adder in [0.,6.,12.]:
            for s in starts:
                known=prior.loc[prior.unit_id.eq(uid)&prior.online_adder.eq(adder)&prior.startup_hours.eq(s)]
                if len(known):
                    m=known.iloc[-1].to_dict(); origin='saved'
                else:
                    result=optimize_mso_transitions(base.price_eur_per_mwh,
                        marginal_cost=costs.marginal_cost_eur_per_mwh,no_load_cost=costs.no_load_cost_eur_per_hour+adder*K,
                        nominal_capacity_mw=K,minimum_load_mw=mso*K,startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw*s,
                        available_capacity=base.available_capacity_mw,initial_online=cfg['parameters']['initial_online'],
                        terminal_value_offline_eur=cfg['terminal_values'][0],terminal_value_online_eur=cfg['terminal_values'][1])
                    m=score(base.generation_mw,result.dispatch,base.valid_for_evaluation.astype(bool),K)
                    assert (result.dispatch.power_mw<=base.available_capacity_mw+1e-8).all()
                    origin='new'; new_runs+=1
                assert m['n_valid_hours']==int(base.valid_for_evaluation.sum())
                row={k:m[k] for k in ['mae_mw','n_valid_hours','observed_online_hours','modeled_online_hours','observed_starts','modeled_starts','starts_same_hour']}
                row.update(unit_id=uid,unit_name=unit['name'],capacity_mw=K,online_adder=adder,startup_hours=s,origin=origin,
                           normalized_mae=100*m['mae_mw']/K,
                           online_share_error_pp=100*(m['modeled_online_hours']-m['observed_online_hours'])/m['n_valid_hours'],
                           start_f1=2*m['starts_same_hour']/(m['modeled_starts']+m['observed_starts']))
                rows.append(row)
        print(unit['name'],'complete',flush=True)
        pd.DataFrame(rows).to_csv(OUT/'metrics.csv',index=False)
    d=pd.DataFrame(rows)
    d.to_csv(OUT/'metrics.csv',index=False)
    summary=[]
    for (adder,s),g in d.groupby(['online_adder','startup_hours']):
        assert len(g)==7
        baseline=d.loc[d.online_adder.eq(adder)&d.startup_hours.eq(0)].set_index('unit_id').loc[g.unit_id]
        summary.append(dict(online_adder=adder,startup_hours=s,mean_normalized_mae=g.normalized_mae.mean(),
            mean_online_share_error_pp=g.online_share_error_pp.mean(),mean_absolute_online_share_error_pp=g.online_share_error_pp.abs().mean(),
            mean_start_f1=g.start_f1.mean(),pooled_start_f1=2*g.starts_same_hour.sum()/(g.modeled_starts.sum()+g.observed_starts.sum()),
            pooled_mae_mw=np.average(g.mae_mw,weights=g.n_valid_hours),unit_hours=g.n_valid_hours.sum(),
            observed_online_hours=g.observed_online_hours.sum(),modeled_online_hours=g.modeled_online_hours.sum(),
            observed_starts=g.observed_starts.sum(),modeled_starts=g.modeled_starts.sum(),matched_starts=g.starts_same_hour.sum(),
            delta_normalized_mae=g.normalized_mae.mean()-baseline.normalized_mae.mean(),
            mae_improved_units=int((g.mae_mw.to_numpy()<baseline.mae_mw.to_numpy()-1e-8).sum())))
    summary=pd.DataFrame(summary)
    summary.to_csv(OUT/'summary.csv',index=False)
    plot(summary,ef,em,mso,starts)
    paths=files+[src/'run_config.json',src/'dispatch_2024.csv',src/'cost_inputs_2024.csv',ROOT/'ramp_optimization.py',ROOT/'fixed_parameters.py']
    settings=dict(new_runs=new_runs,reused_runs=63-new_runs,online_adders=[0,6,12],startup_hours=starts,
        efficiency_full=ef,efficiency_minimum=em,mso_fraction=mso,
        startup_cost_basis='Scenario full-load fuel/CO2 + original variable O&M, excludes added online cost; nominal capacity',
        aggregation='Equal plant means of MAE/K, (modeled_ON-observed_ON)/valid_hours, and event F1; no summation of hourly generation across plants',
        evaluation='Original primary masks per plant; identical across scenarios; missing generation never filled',
        source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    (OUT/'settings.json').write_text(json.dumps(settings,indent=2),encoding='utf-8')
    print(summary.to_string(index=False))

def plot(summary,ef,em,mso,starts):
    fig,axes=plt.subplots(1,3,figsize=(14.8,6.5))
    fig.subplots_adjust(left=.085,right=.96,bottom=.32,top=.79,wspace=.46)
    for key in ['unit_hours','observed_online_hours','observed_starts']:
        assert summary[key].nunique()==1
    first=summary.iloc[0]
    counts=summary.pivot(index='online_adder',columns='startup_hours',values='modeled_starts').loc[[0,6,12],starts].to_numpy()
    for ax,(key,title,cmap,fmt) in zip(axes,[('mean_normalized_mae','MAE [% installierter Leistung]','RdYlGn_r','.2f'),
             ('mean_online_share_error_pp','Abweichung An-Anteil [Prozentpunkte]','RdYlGn_r','+.1f'),
             ('mean_start_f1','F1 der stundengenauen Starts (Anlagenmittel)\nStartanzahl gesamt: Modell / beobachtet','RdYlGn','.3f')]):
        z=summary.pivot(index='online_adder',columns='startup_hours',values=key).loc[[0,6,12],starts].to_numpy()
        kw=dict(vmin=0,vmax=abs(z).max()) if key=='mean_online_share_error_pp' else {}
        im=ax.imshow(np.abs(z) if key=='mean_online_share_error_pp' else z,origin='lower',aspect='auto',cmap=cmap,**kw)
        ax.set_xticks([0,1,2],[f'{s:g}'.replace('.',',') for s in starts]); ax.set_yticks([0,1,2],['0','6','12'])
        ax.set_xlabel('Startkosten [Volllaststunden]'); ax.set_title(title,fontsize=10.5)
        if ax is axes[0]: ax.set_ylabel('Onlineaufschlag [€/MW Kapazität/An-h]')
        for i in range(3):
            for j in range(3):
                rgb=im.cmap(im.norm(abs(z[i,j]) if key=='mean_online_share_error_pp' else z[i,j]))[:3]
                color='white' if sum(rgb)/3<.5 else '#222'
                if key=='mean_start_f1':
                    ax.text(j,i+.13,format(z[i,j],fmt),ha='center',va='center',color=color,fontsize=12)
                    ax.text(j,i-.17,f'{int(counts[i,j])} / {int(first.observed_starts)}',ha='center',va='center',color=color,fontsize=10)
                else:
                    ax.text(j,i,format(z[i,j],fmt),ha='center',va='center',color=color,fontsize=12)
        cb=fig.colorbar(im,ax=ax,shrink=.85)
        if key=='mean_online_share_error_pp': cb.set_label('|Abweichung| [pp]',fontsize=9)
    fig.suptitle('Sieben Anlagen · Onlineaufschlag und Startkosten · 2024',fontsize=16)
    hours=f'{int(first.unit_hours):,}'.replace(',','.')
    online=f'{int(first.observed_online_hours):,}'.replace(',','.')
    fig.text(.53,.17,f'{hours} bewertete Anlagenstunden · davon {online} tatsächlich online · {int(first.observed_starts)} beobachtete Starts',
             ha='center',fontsize=11,fontweight='semibold')
    fig.text(.53,.065,'MAE, Abweichung An-Anteil und F1: gleich gewichtete Anlagenmittel · Startzahlen: Summe über sieben Anlagen\n'
             f'Wirkungsgrade {ef*100:g}/{em*100:g} % · MSO {mso*100:g} % · Start/Stopp über MSO · An ab 10 MW\n'
             'Mittleres Panel: Zahlen mit Vorzeichen, Farbe nach Betrag; Über- und Unterschätzungen können sich im Mittel ausgleichen.',ha='center',fontsize=9)
    buffer=io.BytesIO()
    fig.savefig(buffer,format='png',dpi=200)
    for attempt in range(4):
        try:
            (OUT/'sensitivity_grid.png').write_bytes(buffer.getvalue())
            break
        except OSError:
            if attempt==3: raise
            time.sleep(.5)
    plt.close(fig)

if __name__=='__main__': main()
