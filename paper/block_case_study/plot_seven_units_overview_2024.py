"""Seven plant panels, each with three heatmaps; 2.2:1 PNG overview."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.cm import ScalarMappable
import numpy as np
import pandas as pd
import argparse
import io
import time
from main_startup_comparison_2024 import ROOT
from plot_unit_small_grids_2024 import SLUGS,CONFIGS

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--eta60-50',action='store_true')
    baseline=parser.parse_args().eta60_50
    folder=ROOT/'results'/('seven_units_small_grid_2024' if baseline else 'seven_units_eta58_40_mso40_2024')
    starts=[0,.5,1] if baseline else [0,1,3]
    efficiency,mso=('60/50',30) if baseline else ('58/40',40)
    d=pd.read_csv(folder/'metrics.csv')
    all_rows=pd.concat([pd.read_csv(ROOT/'results'/name/'metrics.csv') for name,*_ in CONFIGS])
    specs=[('normalized_mae','MAE [% Kapazität]','RdYlGn_r',(0,all_rows.normalized_mae.max()),'.1f'),
           ('online_share_error_pp','Δ An-Anteil [pp]','RdYlGn_r',(0,all_rows.online_share_error_pp.abs().max()),'+.1f'),
           ('start_f1','Start-F1','RdYlGn',(0,all_rows.start_f1.max()),'.3f')]
    fig=plt.figure(figsize=(26.4,12))
    lefts=[.027,.274,.521,.768]
    bottoms=[.535,.13]
    width=.211
    for n,uid in enumerate(SLUGS):
        row,col=divmod(n,4)
        left,bottom=lefts[col],bottoms[row]
        g=d.loc[d.unit_id.eq(uid)]
        assert len(g)==9
        first=g.iloc[0]
        title=first.unit_name.replace('Block ','')
        fig.text(left+width/2,bottom+.295,title,ha='center',fontsize=15,fontweight='semibold')
        counts=g.pivot(index='online_adder',columns='startup_hours',values='modeled_starts').loc[[0,6,12],starts].to_numpy()
        for j,(key,label,cmap,limits,fmt) in enumerate(specs):
            ax=fig.add_axes([left+j*(width+.006)/3,bottom,width/3-.008,.245])
            z=g.pivot(index='online_adder',columns='startup_hours',values=key).loc[[0,6,12],starts].to_numpy()
            im=ax.imshow(np.abs(z) if key=='online_share_error_pp' else z,origin='lower',aspect='auto',cmap=cmap,vmin=limits[0],vmax=limits[1])
            ax.set_title(label,fontsize=10,pad=9)
            ax.set_xticks([0,1,2],[f'{s:g}'.replace('.',',') for s in starts])
            ax.set_yticks([0,1,2],['0','6','12'] if j==0 else ['','',''])
            ax.tick_params(length=0,pad=5,labelsize=10)
            for (i,k),v in np.ndenumerate(z):
                rgb=im.cmap(im.norm(abs(v) if key=='online_share_error_pp' else v))[:3]
                color='white' if sum(rgb)/3<.5 else '#222'
                if key=='start_f1':
                    ax.text(k,i+.13,format(v,fmt),ha='center',va='center',fontsize=9,color=color)
                    ax.text(k,i-.19,f'{int(counts[i,k])}/{int(first.observed_starts)}',ha='center',va='center',fontsize=7.5,color=color)
                else:
                    ax.text(k,i,format(v,fmt),ha='center',va='center',fontsize=10,color=color)
        hours=f'{int(first.n_valid_hours):,}'.replace(',','.')
        on=f'{int(first.observed_online_hours):,}'.replace(',','.')
        fig.text(left+width/2,bottom-.046,f'{hours} bewertete Stunden · {on} online · {int(first.observed_starts)} Starts',
                 ha='center',fontsize=10,fontweight='semibold')
    # Shared scale keys occupy the unused eighth panel.
    left=lefts[3]
    fig.text(left+width/2,.425,'Gemeinsame Skalen und Leseschlüssel',ha='center',fontsize=13,fontweight='semibold')
    for j,(key,label,cmap,limits,_) in enumerate(specs):
        cax=fig.add_axes([left+.012,.345-j*.075,width-.025,.014])
        cb=fig.colorbar(ScalarMappable(norm=Normalize(*limits),cmap=cmap),cax=cax,orientation='horizontal')
        cb.ax.tick_params(labelsize=9)
        cb.ax.set_title('|Δ An-Anteil| [pp]' if key=='online_share_error_pp' else label,fontsize=10,pad=7)
    fig.text(left+width/2,.125,'F1-Zellen: F1-Wert oben\nStarts Modell / beobachtet darunter\nStichprobenangaben: beobachtete Werte',ha='center',fontsize=10,linespacing=1.5)
    fig.suptitle('Sieben Anlagen · Sensitivität gegenüber Online- und Startkosten · 2024',fontsize=22,y=.965)
    fig.text(.5,.908,f'Wirkungsgrade {efficiency} % · MSO {mso} % · Start/Stopp über MSO · An ab 10 MW',ha='center',fontsize=14)
    fig.text(.5,.027,'Alle Heatmaps: x = Startkosten [Volllaststunden] · y = Onlineaufschlag [€/MW Kapazität/An-h] · (0, 0) unten links\n'
             'Δ An-Anteil: modelliert minus beobachtet [pp]; Farbe nach Betrag · Identische Bewertungsstunden innerhalb jeder Anlage',
             ha='center',fontsize=11,linespacing=1.5)
    target=folder/'seven_units_overview.png'
    buffer=io.BytesIO()
    fig.savefig(buffer,format='png',dpi=200)
    for attempt in range(4):
        try:
            target.write_bytes(buffer.getvalue())
            break
        except OSError:
            if attempt==3: raise
            time.sleep(.5)
    plt.close(fig)
    print(target)

if __name__=='__main__': main()
