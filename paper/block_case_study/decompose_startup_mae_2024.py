"""Paired additive MAE decomposition at +12 EUR/MW/ON-hour; seven plants."""
import hashlib
import io
import json
import time
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
import pandas as pd
from main_startup_comparison_2024 import ROOT
from fixed_parameters import cost_inputs
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

OUT=ROOT/'results/mae_decomposition_online12_2024'
PARTS=[('false_online','Modell an, Realität aus','#D69A47'),
       ('false_offline','Modell aus, Realität an','#9975B1'),
       ('both_online','Beide an: Leistungsabweichung','#4C8CA7'),
       ('both_offline','Beide aus: Restabweichung','#C2C7CC')]

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    src=ROOT/'results/fixed_parameters_2024'
    cfg=json.loads((src/'run_config.json').read_text(encoding='utf-8'))
    raw=pd.read_csv(src/'dispatch_2024.csv')
    raw['timestamp_utc']=pd.to_datetime(raw.timestamp_utc,utc=True)
    fuel=pd.read_csv(src/'cost_inputs_2024.csv')
    fuel['timestamp_utc']=pd.to_datetime(fuel.timestamp_utc,utc=True)
    prior_path=ROOT/'results/online_adder_transfer_2024/metrics.csv'
    prior=pd.read_csv(prior_path)
    reference_path=ROOT/'results/seven_units_small_grid_2024/metrics.csv'
    reference=pd.read_csv(reference_path)
    rows=[]
    for unit in cfg['resolved_units']:
        uid,K=unit['unit_id'],unit['nominal_capacity_mw']
        base=raw.loc[raw.unit_id.eq(uid)&raw.variant.eq('with_startup')].set_index('timestamp_utc').sort_index()
        thermal=fuel.loc[fuel.unit_id.eq(uid)].set_index('timestamp_utc').sort_index().thermal_cost_eur_per_mwh
        assert thermal.index.equals(base.index)
        for s in [0.,.5]:
            cached=prior.loc[prior.unit_id.eq(uid)&prior.online_adder.eq(12)&prior.startup_hours.eq(s)&prior.mso_percent.eq(30)]
            if len(cached):
                m=cached.iloc[0].to_dict()
                origin='existing online-adder sensitivity'
            else:
                costs=cost_inputs(thermal,{**unit,'efficiency_full':.6,'efficiency_minimum':.5,'minimum_load_mw':.3*K},
                                  {**cfg['parameters'],'startup_full_load_hours':s})
                r=optimize_mso_transitions(base.price_eur_per_mwh,
                    marginal_cost=costs.marginal_cost_eur_per_mwh,no_load_cost=costs.no_load_cost_eur_per_hour+12*K,
                    nominal_capacity_mw=K,minimum_load_mw=.3*K,startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw,
                    available_capacity=base.available_capacity_mw,initial_online=cfg['parameters']['initial_online'],
                    terminal_value_offline_eur=cfg['terminal_values'][0],terminal_value_online_eur=cfg['terminal_values'][1])
                m=score(base.generation_mw,r.dispatch,base.valid_for_evaluation.astype(bool),K)
                origin='recomputed to recover decomposition'
            ref=reference.loc[reference.unit_id.eq(uid)&reference.online_adder.eq(12)&reference.startup_hours.eq(s)]
            assert len(ref)==1
            for k in ['mae_mw','n_valid_hours','modeled_starts','observed_starts','modeled_online_hours','observed_online_hours']:
                np.testing.assert_allclose(m[k],ref.iloc[0][k],atol=1e-8)
            row=dict(unit_id=uid,unit_name=unit['name'],capacity_mw=K,startup_hours=s,origin=origin,
                     **{k:m[k] for k in ['mae_mw','n_valid_hours','observed_starts','modeled_starts','observed_online_hours','modeled_online_hours']})
            row['mae_percent_capacity']=100*m['mae_mw']/K
            for key,_,_ in PARTS:
                row[key+'_hours']=m[key+'_hours']
                row[key+'_mae_mw']=m['mae_mw']*m[key+'_error_share_percent']/100
                row[key+'_mae_pp']=row['mae_percent_capacity']*m[key+'_error_share_percent']/100
            np.testing.assert_allclose(sum(row[key+'_mae_pp'] for key,_,_ in PARTS),row['mae_percent_capacity'],atol=1e-10)
            assert sum(row[key+'_hours'] for key,_,_ in PARTS)==row['n_valid_hours']
            rows.append(row)
        print(unit['name'],'verified',flush=True)
    d=pd.DataFrame(rows)
    d.to_csv(OUT/'metrics.csv',index=False)
    a=d.loc[d.startup_hours.eq(0)].set_index('unit_id')
    b=d.loc[d.startup_hours.eq(.5)].set_index('unit_id').loc[a.index]
    delta=b[[key+'_mae_pp' for key,_,_ in PARTS]]-a[[key+'_mae_pp' for key,_,_ in PARTS]]
    delta['total_delta_mae_pp']=b.mae_percent_capacity-a.mae_percent_capacity
    delta.insert(0,'unit_name',a.unit_name)
    delta.to_csv(OUT/'changes.csv')
    mean=d.groupby('startup_hours')[[key+'_mae_pp' for key,_,_ in PARTS]+['mae_percent_capacity']].mean()
    mean.to_csv(OUT/'equal_unit_means.csv')
    plot(a,b,delta)
    paths=[src/'run_config.json',src/'dispatch_2024.csv',src/'cost_inputs_2024.csv',prior_path,reference_path]
    (OUT/'settings.json').write_text(json.dumps(dict(efficiency_full=.6,efficiency_minimum=.5,mso=.3,online_adder=12,
        startup_hours=[0,.5],transition='startup_shutdown_mso',evaluation='Unchanged primary masks, ON >=10MW',
        decomposition='Category absolute errors divided by ALL valid hours and nominal capacity; categories can change between models',
        source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}),indent=2),encoding='utf-8')
    print('MEANS\n',mean.to_string())
    print('CHANGES\n',delta.to_string())

def plot(a,b,delta):
    shown_parts=[part for part in PARTS if part[0]!='both_offline']
    fig,axes=plt.subplots(1,2,figsize=(19.8,9),gridspec_kw={'width_ratios':[1.2,1]})
    fig.subplots_adjust(left=.17,right=.965,top=.79,bottom=.21,wspace=.27)
    y=np.arange(7)
    for table,offset in [(a,-.18),(b,.18)]:
        left=np.zeros(7)
        for key,label,color in shown_parts:
            vals=table[key+'_mae_pp'].to_numpy()
            axes[0].barh(y+offset,vals,left=left,height=.30,color=color,edgecolor='#222',linewidth=.65)
            for i,v in enumerate(vals):
                if v>=1:
                    axes[0].text(left[i]+v/2,i+offset,f'{v:.1f}',ha='center',va='center',fontsize=9,color='#202020')
            left+=vals
        for i,v in enumerate(left):
            axes[0].text(v+.22,i+offset,f'{table.iloc[i].mae_percent_capacity:.2f}',va='center',fontsize=10,fontweight='semibold')
    labels=[f'{r.unit_name.replace("Block ","")}\n{int(r.n_valid_hours):,} h · {int(r.observed_starts)} Starts'.replace(',','.') for _,r in a.iterrows()]
    axes[0].set_yticks(y,labels)
    axes[0].set_xlim(0,max(a.mae_percent_capacity.max(),b.mae_percent_capacity.max())*1.18)
    axes[0].set_title('MAE-Zerlegung je Anlage\nOberer Balken: ohne Startkosten · Unterer Balken: 0,5 Volllaststunden',fontsize=12,pad=17)
    axes[0].set_xlabel('Beitrag zum MAE [Prozentpunkte der installierten Leistung]')
    pos=np.zeros(7); neg=np.zeros(7)
    for key,label,color in shown_parts:
        v=delta[key+'_mae_pp'].to_numpy()
        left=np.where(v>=0,pos,neg)
        axes[1].barh(y,v,left=left,height=.52,color=color,edgecolor='#222',linewidth=.65)
        pos+=np.maximum(v,0);neg+=np.minimum(v,0)
    net=delta.total_delta_mae_pp.to_numpy()
    axes[1].scatter(net,y,color='#222',marker='D',s=30,zorder=4,label='Gesamtveränderung')
    for i,v in enumerate(net):
        axes[1].text(pos[i]+.16,i,f'{v:+.2f}',va='center',fontsize=10,fontweight='semibold')
    axes[1].axvline(0,color='#333',lw=1)
    axes[1].set_xlim(min(neg.min(),net.min())-.5,max(pos.max(),net.max())+1.2)
    axes[1].set_yticks(y,['']*7)
    axes[1].set_title('Veränderung durch Startkosten\nNegativ: Fehlerbeitrag sinkt · Positiv: Fehlerbeitrag steigt',fontsize=12,pad=17)
    axes[1].set_xlabel('MAE mit minus ohne Startkosten [Prozentpunkte]')
    for ax in axes:
        ax.invert_yaxis(); ax.grid(axis='x',alpha=.16); ax.set_axisbelow(True)
        ax.spines[['top','right']].set_visible(False)
    handles=[Patch(facecolor=c,edgecolor='#222',linewidth=.65,label=l) for _,l,c in shown_parts]+[plt.Line2D([],[],marker='D',ls='',color='#222',label='Gesamtveränderung (rechts)')]
    fig.legend(handles=handles,loc='upper center',bbox_to_anchor=(.56,.925),ncol=2,frameon=False,fontsize=11)
    fig.suptitle('Welchen Teil des Erzeugungsfehlers verändern Startkosten? · Sieben Anlagen · 2024',fontsize=18)
    fig.text(.55,.055,'Wirkungsgrade 60/50 % · MSO 30 % · Start/Stopp über MSO · +12 €/MW Kapazität und An-Stunde\n'
             'Beide Varianten je Anlage auf denselben Stunden bewertet · An ab 10 MW · Links: beobachtete Startzahlen\n'
             'Alle Fehlerbeiträge beziehen sich auf sämtliche Bewertungsstunden; die Zuordnung von Stunden zu Kategorien kann sich ändern.',
             ha='center',fontsize=10,linespacing=1.5)
    buffer=io.BytesIO();fig.savefig(buffer,format='png',dpi=200);plt.close(fig)
    for attempt in range(4):
        try:
            (OUT/'mae_decomposition.png').write_bytes(buffer.getvalue());break
        except OSError:
            if attempt==3:raise
            time.sleep(.5)

if __name__=='__main__':main()
