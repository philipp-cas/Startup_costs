"""PNG figures from saved results; no optimization calls."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from main_startup_comparison_2024 import OUT

def main():
    metrics=pd.read_csv(OUT/'metrics.csv')
    a=metrics.loc[metrics.startup_hours.eq(0)].reset_index(drop=True)
    b=metrics.loc[metrics.startup_hours.eq(.8)].reset_index(drop=True)
    assert a.unit_id.equals(b.unit_id)
    names=a.unit_name.str.replace('Block ','',regex=False)
    y=np.arange(len(a))
    colors=['#8796a5','#287e77']
    labels=['Ohne Startkosten','Startkosten: 0,8 Volllaststunden']
    plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False})
    def base(n,width=16):
        fig,axes=plt.subplots(1,n,figsize=(width,6.8),squeeze=False)
        fig.subplots_adjust(left=.14,right=.99,bottom=.2,top=.79,wspace=.25)
        for i,ax in enumerate(axes[0]):
            ax.set_yticks(y,names if i==0 else ['']*len(y))
            ax.invert_yaxis()
            ax.grid(axis='x',alpha=.15)
        return fig,axes[0]
    def save(fig,name,footer):
        fig.text(.55,.055,'2024 · 60/50 % Wirkungsgrad · MSO 30 % · Start/Stopp über MSO · +10 €/MW Kapazität und An-Stunde\n'+footer,ha='center',fontsize=9)
        fig.savefig(OUT/name,dpi=200)
        plt.close(fig)
    fig,axes=base(3)
    for ax,(key,xlabel,obs) in zip(axes,[('mae_percent_capacity','MAE [% installierter Leistung]',None),('modeled_starts','Starts','observed_starts'),('modeled_online_hours','An-Stunden','observed_online_hours')]):
        for d,offset,c,label in zip([a,b],[-.18,.18],colors,labels):
            ax.barh(y+offset,d[key],height=.32,color=c,label=label)
        if obs:
            ax.scatter(a[obs],y,marker='|',s=230,color='#222',linewidths=2,label='Beobachtet',zorder=4)
        else:
            for i in y:
                ax.text(max(a.loc[i,key],b.loc[i,key])+.3,i,f'{100*(a.loc[i,key]-b.loc[i,key])/a.loc[i,key]:+.1f} %',va='center',fontsize=9)
        ax.set_xlim(0,max(a[key].max(),b[key].max(),a[obs].max() if obs else 0)*(1.32 if not obs else 1.08))
        ax.set_xlabel(xlabel)
    fig.suptitle('Beitrag der Startkosten · Erzeugung und Betriebsentscheidungen',fontsize=17)
    fig.legend(*axes[1].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.56,.93),ncol=3,frameon=False)
    save(fig,'01_startup_contribution.png','Identische Bewertungsstunden je Anlage · Prozentangaben links: MAE-Reduktion durch Startkosten')
    fig,axes=base(2,14)
    parts=[('false_online','Modell an, Realität aus','#d28b45'),('false_offline','Modell aus, Realität an','#8d70a8'),('both_online','Beide an','#4c91a4'),('both_offline','Beide aus','#b9c2c8')]
    for ax,d,title in zip(axes,[a,b],labels):
        left=np.zeros(len(d))
        for key,label,c in parts:
            value=d.mae_percent_capacity*d[key+'_error_share_percent']/100
            ax.barh(y,value,left=left,color=c,label=label,height=.62)
            left+=value
        np.testing.assert_allclose(left,d.mae_percent_capacity)
        ax.set_title(title)
        ax.set_xlabel('Beitrag zum MAE [Prozentpunkte der Kapazität]')
        ax.set_xlim(0,max(a.mae_percent_capacity.max(),b.mae_percent_capacity.max())*1.06)
    fig.suptitle('Welche Erzeugungsfehler verändern sich durch Startkosten?',fontsize=16)
    fig.legend(*axes[0].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.56,.93),ncol=4,frameon=False,fontsize=10)
    save(fig,'02_error_components.png','An ab 10 MW · Beiträge summieren sich zum gesamten MAE je Anlage; Kapazitätsnormierung ist kein MAPE')
    fig,axes=base(3)
    for ax,(key,title) in zip(axes[:2],[('start_precision','Anteil modellierter Starts,\ndie stundengenau zutreffen [%]'),('start_recall','Anteil beobachteter Starts,\ndie stundengenau getroffen werden [%]')]):
        for d,offset,c,label in zip([a,b],[-.18,.18],colors,labels):
            ax.barh(y+offset,100*d[key],height=.32,color=c,label=label)
        ax.set_xlabel(title)
        ax.set_xlim(0,60)
    for d,offset,c,label in zip([a,b],[-.18,.18],colors,labels):
        axes[2].barh(y+offset,d.modeled_median_episode_hours,height=.32,color=c,label=label)
    axes[2].scatter(a.observed_median_episode_hours,y,marker='|',s=230,color='#222',linewidths=2,label='Beobachtet',zorder=4)
    axes[2].set_xlabel('Median zusammenhängender Betriebsdauer [h]')
    axes[2].set_xlim(left=0)
    fig.suptitle('Startzeitpunkte und Dauer der Betriebsphasen',fontsize=17)
    fig.legend(*axes[2].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.56,.93),ncol=3,frameon=False)
    save(fig,'03_start_timing_and_duration.png','Starts nur zwischen benachbarten gültigen Stunden · Betriebsdauer: nur vollständig beobachtbare Episoden, keine Überbrückung von Datenlücken')

if __name__=='__main__':
    main()
