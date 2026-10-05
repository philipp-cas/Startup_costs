"""Requested nine cases: online adders 0/6/12, startup hours 0/.5/1."""
import json
import argparse
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
from main_startup_comparison_2024 import ROOT
from fixed_parameters import cost_inputs
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

OUT=ROOT/'results/irsching4_small_grid_2024'
UID='11WD2IRG4000061X'

def main():
    global OUT
    parser=argparse.ArgumentParser()
    parser.add_argument('--variable',action='store_true',help='Use variable adders 5/10/15 EUR/MWh instead of online adders')
    variable=parser.parse_args().variable
    if variable:
        OUT=ROOT/'results/irsching4_variable_small_grid_2024'
    OUT.mkdir(parents=True,exist_ok=True)
    src=ROOT/'results/fixed_parameters_2024'
    cfg=json.loads((src/'run_config.json').read_text(encoding='utf-8'))
    unit=next(u for u in cfg['resolved_units'] if u['unit_id']==UID)
    K=unit['nominal_capacity_mw']
    raw=pd.read_csv(src/'dispatch_2024.csv')
    raw['timestamp_utc']=pd.to_datetime(raw.timestamp_utc,utc=True)
    base=raw.loc[raw.unit_id.eq(UID)&raw.variant.eq('with_startup')].set_index('timestamp_utc').sort_index()
    fuel=pd.read_csv(src/'cost_inputs_2024.csv')
    fuel['timestamp_utc']=pd.to_datetime(fuel.timestamp_utc,utc=True)
    thermal=fuel.loc[fuel.unit_id.eq(UID)].set_index('timestamp_utc').sort_index().thermal_cost_eur_per_mwh
    assert thermal.index.equals(base.index)
    costs=cost_inputs(thermal,{**unit,'efficiency_full':.6,'efficiency_minimum':.5,'minimum_load_mw':.3*K},
                      {**cfg['parameters'],'startup_full_load_hours':1.})
    old=pd.concat([pd.read_csv(ROOT/'results'/p) for p in
        ['heatmaps_mso_startup_2024/metrics.csv','online_adder_transfer_2024/metrics.csv']],ignore_index=True)
    old=old.loc[old.unit_id.eq(UID)&old.mso_percent.eq(30)]
    if variable:
        fit=pd.read_csv(ROOT/'results/fit_diagnostics_irsching4_2024/parameter_results.csv')
        fit=fit.loc[fit['mode'].eq('mso')&fit.efficiency_full.eq(.6)&fit.efficiency_minimum.eq(.5)&fit.mso.eq(.3)].copy()
        fit['adder']=fit.operating_markup_eur_per_mwh
        explored=pd.read_csv(ROOT/'results/explore_startup_effect_2024/metrics.csv')
        explored=explored.loc[explored.unit_id.eq(UID)&explored.design.eq('variable15')].copy()
        explored['adder']=explored.variable_adder
        old=pd.concat([fit,explored],ignore_index=True)
    else:
        old['adder']=old.online_adder
    rows=[]
    adders=[5.,10.,15.] if variable else [0.,6.,12.]
    for adder in adders:
        for s in [0.,.5,1.]:
            known=old.loc[old.adder.eq(adder)&old.startup_hours.eq(s)]
            if len(known):
                m=known.iloc[0].to_dict()
                origin='saved result'
            else:
                result=optimize_mso_transitions(base.price_eur_per_mwh,
                    marginal_cost=costs.marginal_cost_eur_per_mwh+(adder if variable else 0),
                    no_load_cost=costs.no_load_cost_eur_per_hour+(0 if variable else adder*K),
                    nominal_capacity_mw=K,minimum_load_mw=.3*K,startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw*s,
                    available_capacity=base.available_capacity_mw,initial_online=cfg['parameters']['initial_online'],
                    terminal_value_offline_eur=cfg['terminal_values'][0],terminal_value_online_eur=cfg['terminal_values'][1])
                m=score(base.generation_mw,result.dispatch,base.valid_for_evaluation.astype(bool),K)
                origin='new run'
            row={k:m[k] for k in ['mae_mw','n_valid_hours','modeled_online_hours','observed_online_hours',
                'modeled_starts','observed_starts','starts_same_hour']}
            assert row['n_valid_hours']==5987 and row['observed_starts']==142
            row.update(adder=adder,online_adder=0 if variable else adder,variable_adder=adder if variable else 0,startup_hours=s,origin=origin,
                       start_f1=2*m['starts_same_hour']/(m['modeled_starts']+m['observed_starts']),
                       online_hours_error=m['modeled_online_hours']-m['observed_online_hours'])
            rows.append(row)
    d=pd.DataFrame(rows)
    d.to_csv(OUT/'metrics.csv',index=False)
    fig,axes=plt.subplots(1,3,figsize=(13.8,5.2))
    fig.subplots_adjust(left=.08,right=.96,bottom=.24,top=.8,wspace=.45)
    for ax,(key,title,cmap,fmt) in zip(axes,[('mae_mw','MAE [MW]','YlOrRd','.1f'),
            ('online_hours_error','Abweichung An-Stunden [h]','RdBu_r','+.0f'),('start_f1','F1 der stundengenauen Starts','Blues','.3f')]):
        z=d.pivot(index='adder',columns='startup_hours',values=key).to_numpy()
        kw={'vmin':-abs(z).max(),'vmax':abs(z).max()} if key=='online_hours_error' else {}
        im=ax.imshow(z,cmap=cmap,aspect='auto',**kw)
        ax.set_xticks([0,1,2],['0','0,5','1'])
        ax.set_yticks([0,1,2],[f'{v:g}' for v in adders])
        ax.set_xlabel('Startkosten [Volllaststunden]')
        ax.set_title(title,fontsize=11)
        if ax is axes[0]: ax.set_ylabel('Variabler Aufschlag [€/MWh]' if variable else 'Onlineaufschlag [€/MW Kapazität/An-h]')
        for i in range(3):
            for j in range(3):
                rgb=im.cmap(im.norm(z[i,j]))[:3]
                ax.text(j,i,format(z[i,j],fmt),ha='center',va='center',color='white' if sum(rgb)/3<.5 else '#222')
        fig.colorbar(im,ax=ax,shrink=.85)
    fig.suptitle('Irsching 4 · '+('Variable Zusatzkosten' if variable else 'Onlineaufschlag')+' und Startkosten · 2024',fontsize=15)
    fig.text(.5,.055,'Wirkungsgrade 60/50 % · MSO 30 % · Start/Stopp über MSO · 5.987 identische Bewertungsstunden\n'
             'Beobachtet: 2.008 An-Stunden und 142 Starts · An ab 10 MW',ha='center',fontsize=10)
    fig.savefig(OUT/'sensitivity_grid.png',dpi=200)
    plt.close(fig)
    (OUT/'settings.json').write_text(json.dumps(dict(efficiency_full=.6,efficiency_minimum=.5,mso=.3,
        transition='startup_shutdown_mso',startup_hours=[0,.5,1],adders=adders,
        adder_type='variable_eur_per_mwh' if variable else 'online_eur_per_mw_capacity_hour',
        startup_cost_basis='Original full-load fuel/CO2 and 2 EUR/MWh VOM; added surcharge excluded',
        evaluation='Original primary mask, 5987 hours; starts only across adjacent valid hours; >=10 MW ON'),indent=2),encoding='utf-8')
    print(d.to_string(index=False))

if __name__=='__main__':
    main()
