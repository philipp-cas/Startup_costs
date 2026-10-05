"""Selected startup-cost mechanisms; optionally two mechanisms for one plant."""
import argparse
import hashlib
import io
import json
import time
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from main_startup_comparison_2024 import ROOT
from fixed_parameters import cost_inputs
from ramp_optimization import optimize_mso_transitions
from sensitivity_irsching4_2024 import score

OUT=ROOT/'results/startup_mechanism_2024'

def runs(mask):
    x=np.r_[False,np.asarray(mask,dtype=bool),False].astype(int)
    return zip(np.flatnonzero(np.diff(x)==1),np.flatnonzero(np.diff(x)==-1))

def compute(two_mechanisms=False, unit_name='Irsching 4'):
    OUT.mkdir(parents=True,exist_ok=True)
    src=ROOT/'results/fixed_parameters_2024'
    cfg=json.loads((src/'run_config.json').read_text(encoding='utf-8'))
    raw=pd.read_csv(src/'dispatch_2024.csv')
    raw['timestamp_utc']=pd.to_datetime(raw.timestamp_utc,utc=True)
    fuel=pd.read_csv(src/'cost_inputs_2024.csv')
    fuel['timestamp_utc']=pd.to_datetime(fuel.timestamp_utc,utc=True)
    reference=pd.read_csv(ROOT/'results/seven_units_small_grid_2024/metrics.csv')
    candidates=[]; frames={}
    for unit in cfg['resolved_units']:
        if two_mechanisms and unit['name'] != unit_name:
            continue
        uid,K=unit['unit_id'],unit['nominal_capacity_mw']
        base=raw.loc[raw.unit_id.eq(uid)&raw.variant.eq('with_startup')].set_index('timestamp_utc').sort_index()
        thermal=fuel.loc[fuel.unit_id.eq(uid)].set_index('timestamp_utc').sort_index().thermal_cost_eur_per_mwh
        assert base.index.equals(thermal.index)
        costs=cost_inputs(thermal,{**unit,'efficiency_full':.6,'efficiency_minimum':.5,'minimum_load_mw':.3*K},
                          {**cfg['parameters'],'startup_full_load_hours':.5})
        results={}
        for s in [0.,.5]:
            result=optimize_mso_transitions(base.price_eur_per_mwh,
                marginal_cost=costs.marginal_cost_eur_per_mwh,no_load_cost=costs.no_load_cost_eur_per_hour+12*K,
                nominal_capacity_mw=K,minimum_load_mw=.3*K,startup_cost_eur_per_mw=costs.prescribed_startup_cost_eur_per_mw*(s/.5),
                available_capacity=base.available_capacity_mw,initial_online=cfg['parameters']['initial_online'],
                terminal_value_offline_eur=cfg['terminal_values'][0],terminal_value_online_eur=cfg['terminal_values'][1])
            metrics=score(base.generation_mw,result.dispatch,base.valid_for_evaluation.astype(bool),K)
            ref=reference.loc[reference.unit_id.eq(uid)&reference.online_adder.eq(12)&reference.startup_hours.eq(s)].iloc[0]
            for key in ['mae_mw','modeled_starts','modeled_online_hours']:
                np.testing.assert_allclose(metrics[key],ref[key],atol=1e-8)
            results[s]=result.dispatch
        g=pd.DataFrame(dict(observed=base.generation_mw,without=results[0].power_mw,with_start=results[.5].power_mw,
                           valid=base.valid_for_evaluation.astype(bool),price=base.price_eur_per_mwh,
                           operating_profit_without=results[0].profit_eur/K,
                           operating_profit_with=(results[.5].profit_eur+results[.5].start*costs.prescribed_startup_cost_eur_per_mw*K)/K,
                           start_without=results[0].start,start_with=results[.5].start,
                           startup_charge=costs.prescribed_startup_cost_eur_per_mw))
        frames[uid]=g
        # Fully bounded model runs, all hours including 12-hour context valid;
        # higher-start-cost model stays OFF throughout the selected run.
        for start,end in runs(g.without.ge(10)):
            if not 3<=end-start<=36 or start<12 or end+12>len(g): continue
            w=g.iloc[start-12:end+12]
            e=g.iloc[start:end]
            if not w.valid.all() or not g.with_start.iloc[start-1:end+1].lt(10).all(): continue
            gain=((e.without-e.observed).abs()-(e.with_start-e.observed).abs()).sum()/K
            profit=e.operating_profit_without.sum()
            charge=g.startup_charge.iloc[start]
            # Select examples for which the full rejected run cannot cover its start cost.
            if not 0<profit<charge: continue
            actual_on=int(e.observed.ge(10).sum())
            kind='benefit' if actual_on==0 and gain>0 else 'counterexample' if actual_on>=.8*len(e) and gain<0 else None
            if kind:
                candidates.append(dict(kind=kind,unit_id=uid,unit_name=unit['name'],capacity_mw=K,
                    start=start,end=end,window_start=start-12,window_end=end+12,
                    event_start_utc=str(g.index[start]),event_end_utc=str(g.index[end]),
                    hours=end-start,observed_online_hours=actual_on,
                    reduction_absolute_error_capacity_hours=float(gain),operating_surplus_eur_per_mw=float(profit),
                    start_cost_eur_per_mw=float(charge)))
        if two_mechanisms:
            differences=list(runs(~np.isclose(g.without,g.with_start)))
            for gap_start,gap_end in runs(g.without.lt(10)):
                if not 2<=gap_end-gap_start<=10 or gap_start<12 or gap_end+12>=len(g):continue
                if not g.with_start.iloc[gap_start-1:gap_end+2].ge(10).all():continue
                if g.observed.iloc[gap_start:gap_end].ge(10).mean()<.8:continue
                block=next(((lo,hi) for lo,hi in differences if lo<=gap_start and hi>=gap_end),None)
                if block is None:continue
                lo,hi=block
                # Include rejoining hour, even when both schedules reach MSO there.
                hi=max(hi,gap_end+1)
                if lo<12 or hi+12>len(g) or not g.valid.iloc[lo-12:hi+12].all():continue
                if not np.isclose(g.without.iloc[lo-1],g.with_start.iloc[lo-1]):continue
                if not np.isclose(g.without.iloc[hi],g.with_start.iloc[hi]):continue
                e=g.iloc[lo:hi]
                if e.start_without.sum()!=1 or e.start_with.sum()!=0:continue
                loss=(e.operating_profit_without-e.operating_profit_with).sum()
                charge=g.startup_charge.iloc[gap_end]
                gain=((e.without-e.observed).abs()-(e.with_start-e.observed).abs()).sum()/K
                if not 0<loss<charge or gain<=0:continue
                candidates.append(dict(kind='bridge',unit_id=uid,unit_name=unit['name'],capacity_mw=K,
                    start=lo,end=hi,window_start=lo-12,window_end=hi+12,
                    event_start_utc=str(g.index[lo]),event_end_utc=str(g.index[hi]),
                    gap_start_utc=str(g.index[gap_start]),gap_end_utc=str(g.index[gap_end]),gap_hours=gap_end-gap_start,
                    hours=hi-lo,observed_online_hours=int(e.observed.ge(10).sum()),
                    reduction_absolute_error_capacity_hours=float(gain),operating_surplus_eur_per_mw=float(loss),
                    start_cost_eur_per_mw=float(charge)))
        print(unit['name'],'validated; candidates',len(candidates),flush=True)
    c=pd.DataFrame(candidates)
    assert {'benefit','counterexample'}.issubset(set(c.kind))
    selected=[c.loc[c.kind.eq('benefit')].sort_values('reduction_absolute_error_capacity_hours',ascending=False).iloc[0].to_dict(),
              c.loc[c.kind.eq('counterexample')].sort_values('reduction_absolute_error_capacity_hours').iloc[0].to_dict()]
    if two_mechanisms:
        c.to_csv(OUT/'candidate_events.csv',index=False)
        if not c.kind.eq('bridge').any():raise RuntimeError('No validated bridging example under fixed assumptions')
        # Prefer examples close to median duration, then the stronger generation fit.
        chosen=[]
        for kind in ['benefit','bridge']:
            pool=c.loc[c.kind.eq(kind)].copy()
            if kind=='benefit':pool=pool.loc[pool.hours.between(3,8)]
            pool['duration_distance']=(pool.hours-pool.hours.median()).abs()
            chosen.append(pool.sort_values(['duration_distance','reduction_absolute_error_capacity_hours'],ascending=[True,False]).iloc[0].drop('duration_distance').to_dict())
        selected=chosen
        assert len({e['unit_id'] for e in selected}) == 1
    selected=[{key: None if pd.isna(value) else value for key,value in event.items()} for event in selected]
    c.to_csv(OUT/'candidate_events.csv',index=False)
    for n,event in enumerate(selected):
        g=frames[event['unit_id']]
        g.iloc[int(event['window_start']):int(event['window_end'])].to_csv(OUT/f'window_{n}.csv',index_label='timestamp_utc')
    paths=[src/'run_config.json',src/'dispatch_2024.csv',src/'cost_inputs_2024.csv',ROOT/'ramp_optimization.py',ROOT/'fixed_parameters.py']
    settings=dict(efficiency_full=.6,efficiency_minimum=.5,mso=.3,online_adder=12,startup_hours=[0,.5],
        selection='All seven plants: complete 3-36h no-start-cost ON runs suppressed with S=.5; 12h valid context on both sides; operating surplus positive but below start charge. Benefit: observed OFF throughout. Counterexample: observed ON >=80% of event. Select maximum normalized error reduction and maximum worsening respectively.',
        interpretation='Selected contrasting mechanisms, not representative periods. Surplus is for the rejected no-start-cost schedule, not an inferred real operator profit.',
        events=selected,source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    if two_mechanisms:
        settings.update(selected_unit=unit_name,selection='Both examples from the same specified plant. Benefit: suppressed 3-8h episode, observed OFF throughout, surplus below start charge. Bridge: 2-10h no-S OFF gap, S=.5 and actual remain ON (actual >=80%); schedules rejoin same power state; exactly one avoided start, foregone operating surplus between zero and saved restart cost. Each type: closest to median eligible event duration, then greatest normalized error reduction. 12h valid context on both sides.',
            interpretation='Illustrative successful mechanisms selected using observations, not representative or independent validation. Bridging cost includes output differences around shutdown/restart, not just the OFF gap.')
    (OUT/'settings.json').write_text(json.dumps(settings,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(selected,indent=2,ensure_ascii=False))

def plot():
    settings=json.loads((OUT/'settings.json').read_text(encoding='utf-8'))
    two_mechanisms=any(e['kind']=='bridge' for e in settings['events'])
    src=ROOT/'results/fixed_parameters_2024'
    cfg=json.loads((src/'run_config.json').read_text(encoding='utf-8'))
    fuel=pd.read_csv(src/'cost_inputs_2024.csv')
    fuel['timestamp_utc']=pd.to_datetime(fuel.timestamp_utc,utc=True)
    fig,axes=plt.subplots(2,2,figsize=(22,10),sharex='col',gridspec_kw={'height_ratios':[1.5,1]})
    fig.subplots_adjust(left=.07,right=.94,bottom=.35,top=.85,hspace=.48,wspace=.35)
    price_axes=[]; price_values=[]; cumulative_axes=[]
    rate_maxima=[]; cash_maxima=[]
    colors=['#242424','#C48235','#287E77']
    for col,event in enumerate(settings['events']):
        bridge=event['kind']=='bridge'
        g=pd.read_csv(OUT/f'window_{col}.csv',index_col='timestamp_utc',parse_dates=True)
        g.index=pd.to_datetime(g.index,utc=True)
        K=event['capacity_mw']; start=pd.Timestamp(event['event_start_utc']); end=pd.Timestamp(event['event_end_utc'])
        if two_mechanisms and not bridge:
            # Focus on the isolated afternoon episode, without the unrelated morning run.
            g=g.loc[(g.index>=start-pd.Timedelta(hours=3))&(g.index<end+pd.Timedelta(hours=6))]
        unit=next(u for u in cfg['resolved_units'] if u['unit_id']==event['unit_id'])
        thermal=fuel.loc[fuel.unit_id.eq(event['unit_id'])].set_index('timestamp_utc').thermal_cost_eur_per_mwh.reindex(g.index)
        assert thermal.notna().all()
        costs=cost_inputs(thermal,{**unit,'efficiency_full':settings['efficiency_full'],
            'efficiency_minimum':settings['efficiency_minimum'],'minimum_load_mw':settings['mso']*K},
            {**cfg['parameters'],'startup_full_load_hours':.5})
        full_average=(costs.full_load_cost_eur_per_hour+settings['online_adder']*K)/K
        min_average=(costs.minimum_load_cost_eur_per_hour+settings['online_adder']*K)/(settings['mso']*K)
        implied_surplus=((g.price-costs.marginal_cost_eur_per_mwh)*g.without
            -(costs.no_load_cost_eur_per_hour+settings['online_adder']*K)*g.without.ge(10))/K
        np.testing.assert_allclose(implied_surplus,g.operating_profit_without,atol=1e-8)
        ax=axes[0,col]
        price_ax=ax.twinx()
        price_ax.step(g.index,g.price,where='post',color='#3569B0',lw=1.7,label='Day-ahead price')
        price_ax.step(g.index,full_average,where='post',color='#8B64A4',lw=1.2,ls='-.',label='Average operating cost at full load')
        price_ax.step(g.index,min_average,where='post',color='#8B64A4',lw=1.4,ls=':',label='Average operating cost at minimum load')
        price_ax.set_ylabel('Price / operating cost [€/MWh]')
        price_ax.spines['top'].set_visible(False)
        price_axes.append(price_ax)
        price_values.extend([g.price.min(),g.price.max(),full_average.min(),min_average.max()])
        ax.set_zorder(price_ax.get_zorder()+1)
        ax.patch.set_visible(False)
        for key,label,color,style in zip(['observed','without','with_start'],
                ['Observed generation','Modelled generation without start-up costs',
                 'Modelled generation with start-up costs'],colors,['-','--','--']):
            ax.step(g.index,100*g[key]/K,where='post',color=color,lw=2 if key=='observed' else 1.8,ls=style,label=label)
        ax.axvspan(start,end,color='#aaa',alpha=.14)
        title='Avoided shutdown and restart' if bridge else ('Avoided start-up' if event['kind']=='benefit' else 'Missed operating episode')
        ax.set_title(f'({chr(97+col)}) {title} · {event["unit_name"]} · {start:%d %b %Y}',loc='left',fontsize=13,pad=12)
        ax.set_ylabel('Generation [% of installed capacity]')
        ax.set_ylim(-5,max(108,100*g.observed.max()/K+4))
        ax.set_xlim(g.index[0],g.index[-1]+pd.Timedelta(hours=1))
        locator=mdates.HourLocator(byhour=[0,6,12,18])
        ax.xaxis.set_major_locator(locator); ax.xaxis.set_major_formatter(mdates.DateFormatter('%d %b\n%H:%M'))
        ax.tick_params(axis='x',labelbottom=True)
        e=g.loc[(g.index>=start)&(g.index<end)]
        # Same counterfactual comparison in both panels, before start-up charges.
        amounts=e.operating_profit_without-e.operating_profit_with
        np.testing.assert_allclose(amounts.sum(),event['operating_surplus_eur_per_mw'],atol=1e-8)
        x=e.index.append(pd.DatetimeIndex([end]));cum=np.r_[0,amounts.cumsum()]
        assert len(x)==len(cum) and x[0]==start and x[-1]==end
        low=axes[1,col]
        low.axvspan(start,end,color='#aaa',alpha=.14)
        hourly=np.r_[amounts.to_numpy(),0.]
        low.fill_between(x,0,np.maximum(hourly,0),step='post',color='#CE7474',alpha=.45,label='Surplus forgone with start-up costs')
        low.fill_between(x,0,np.minimum(hourly,0),step='post',color='#69A978',alpha=.45,label='Surplus gained with start-up costs')
        low.step(x,hourly,where='post',color='#555',lw=.8)
        cash=low.twinx()
        cumulative_axes.append(cash)
        cash.plot(x,cum,drawstyle='steps-post',color='#242424',lw=2,marker='o',ms=3.5,
                  label='Cumulative operating surplus difference')
        cash.axhline(event['start_cost_eur_per_mw'],ls='--',color='#555',lw=1.5,label='Avoided start-up cost')
        low.axhline(0,lw=.7,color='#555')
        cash.scatter([x[-1]],[cum[-1]],color='#242424',s=30,zorder=4)
        low.set_xlim(g.index[0],g.index[-1]+pd.Timedelta(hours=1))
        cash.text(end+pd.Timedelta(hours=.6),cum[-1],f'{cum[-1]:.1f} €/MW',va='center',fontsize=11,
                 bbox=dict(facecolor='white',edgecolor='none',pad=1.5))
        cash.text(end+pd.Timedelta(hours=.6),event['start_cost_eur_per_mw'],f'{event["start_cost_eur_per_mw"]:.1f} €/MW',va='center',fontsize=11,
                 bbox=dict(facecolor='white',edgecolor='none',pad=1.5))
        low.set_ylabel('Operating surplus difference\n[€/MW of capacity/h]')
        cash.set_ylabel('Cumulative difference / start-up cost\n[€/MW of capacity]')
        cash.spines['top'].set_visible(False)
        rate_maxima.append(max(abs(hourly).max(),1))
        cash_maxima.append(max(abs(cum).max(),event['start_cost_eur_per_mw']))
        low.set_xlabel('Delivery time (UTC)')
        low.set_title(f'({chr(99+col)}) '+('Surplus forgone by remaining online' if bridge else 'Surplus forgone by remaining offline'),fontsize=12,loc='left')
        for a in [ax,low]:
            a.grid(alpha=.16);a.spines[['top','right']].set_visible(False)
    # Identical limits and tick intervals across columns, separately for rates and totals.
    rate_range=float(np.ceil(max(rate_maxima)*1.1/10)*10)
    cash_range=float(np.ceil(max(cash_maxima)*1.1/10)*10)
    for a in axes[1]:
        a.set_ylim(-rate_range,rate_range)
        a.set_yticks(np.linspace(-rate_range,rate_range,5))
    for a in cumulative_axes:
        a.set_ylim(-cash_range,cash_range)
        a.set_yticks(np.linspace(-cash_range,cash_range,5))
    handles,labels=axes[0,0].get_legend_handles_labels()
    ph,pl=price_axes[0].get_legend_handles_labels()
    span=max(price_values)-min(price_values)
    for ax in price_axes: ax.set_ylim(min(price_values)-.08*span,max(price_values)+.08*span)
    fig.legend(handles+ph,labels+pl,loc='upper center',bbox_to_anchor=(.51,.99),ncol=2,frameon=False,fontsize=11)
    handles,labels=axes[1,0].get_legend_handles_labels()
    ch,cl=cumulative_axes[0].get_legend_handles_labels()
    if two_mechanisms:
        for col in range(2):
            h,l=cumulative_axes[col].get_legend_handles_labels()
            fig.legend(h,l,loc='lower center',bbox_to_anchor=(.255 if col==0 else .755,.23),ncol=1,frameon=False,fontsize=10.5)
    else:
        fig.legend(handles+ch,labels+cl,loc='lower center',bbox_to_anchor=(.51,.23),ncol=2,frameon=False,fontsize=10.5)
    assumptions=(f'Assumptions: full-load/minimum-load efficiency = {settings["efficiency_full"]:.0%}/{settings["efficiency_minimum"]:.0%}; '
        f'minimum stable output (MSO) = {settings["mso"]:.0%} of installed capacity; '
        f'additional online cost = {settings["online_adder"]:g} €/MW of installed capacity per online hour.')
    notes=[assumptions,
        'Both models optimise hourly dispatch with perfect price foresight; start-up and shutdown each require an MSO hour. Only the start-up cost differs between models.',
        'Start-up cost: zero versus the cost of 0.5 full-load hours (fuel, emissions and variable O&M), evaluated at the start hour; the additional online cost is excluded from this charge.',
        'Upper panels: observed and modelled generation, day-ahead prices and average operating costs. Operating costs include the online cost but exclude start-up costs.']
    if two_mechanisms:
        left,right=settings['events']
        notes.extend([
            f'(a, c) Avoided start-up: the rejected operating episode yields {left["operating_surplus_eur_per_mw"]:.1f} €/MW before start-up costs, below the {left["start_cost_eur_per_mw"]:.1f} €/MW start-up charge; observed generation remains below 10 MW.',
            f'(b, d) Avoided restart: continued operation costs an additional {right["operating_surplus_eur_per_mw"]:.1f} €/MW relative to shutdown and restart, before start-up costs, and avoids a {right["start_cost_eur_per_mw"]:.1f} €/MW restart charge.',
            'Both lower panels show operating surplus without start-up costs minus operating surplus with start-up costs, excluding start-up charges from both surplus calculations.',
            'Red areas: surplus forgone under the start-up-cost model; green areas: surplus gained. Panel (d) includes shutdown/start-up output differences, not just the offline gap.',
            'Black curves with markers accumulate hourly differences at each hour-end; dashed lines show avoided start-up charges at the counterfactual start time. Lower panels share scales; amounts are per MW of capacity.',
            'Grey shading marks the accounting interval; upper and lower panels share time axes within each column. All displayed hours pass the evaluation mask, including unavailability and redispatch exclusions.',
            'Selection: two observed-consistent examples from the same plant, prioritising median eligible duration, then error reduction. These are selected mechanism illustrations, not representative annual validation.'])
    else:
        notes.extend([
            'Lower panels: operating surplus without start-up costs minus operating surplus with start-up costs, excluding start-up charges. Red indicates surplus forgone; green indicates surplus gained.',
            'Black curves with markers accumulate hourly contributions at each hour-end (right axes); dashed horizontal lines show the start-up charge. Monetary amounts are per MW of installed capacity.',
            'Grey shading marks the accounting interval. All displayed hours pass the evaluation mask, including unavailability and redispatch exclusions.',
            'The examples were selected for the largest improvement and deterioration in generation error from start-up suppression; they are not representative annual validation.'])
    fig.text(.07,.207,'\n'.join(notes),ha='left',va='top',fontsize=9.5,linespacing=1.45)
    buffer=io.BytesIO();fig.savefig(buffer,format='png',dpi=200);plt.close(fig)
    for attempt in range(4):
        try:
            (OUT/'startup_mechanism.png').write_bytes(buffer.getvalue());break
        except OSError:
            if attempt==3: raise
            time.sleep(.5)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plot-only',action='store_true');parser.add_argument('--two-mechanisms',action='store_true')
    parser.add_argument('--unit',default='Irsching 4',help='Plant used for both examples with --two-mechanisms')
    args=parser.parse_args()
    if args.two_mechanisms:OUT=ROOT/'results/startup_two_mechanisms_2024'
    if not args.plot_only:compute(args.two_mechanisms,args.unit)
    plot()
