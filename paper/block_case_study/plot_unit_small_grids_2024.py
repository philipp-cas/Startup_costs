"""Render both existing seven-unit experiments as individual PNGs; no solver."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import io
import time
from main_startup_comparison_2024 import ROOT

SLUGS={'11WD2IRG4000061X':'irsching_4','11WD2IRG5000062N':'irsching_5',
       '11WD7HERD2G-H6-X':'herdecke_6','11WD7KWHU1GBL10E':'hamm_uentrop_10',
       '11WD7KWHU1GBL20B':'hamm_uentrop_20','11WD7KWKN-KW-EEN':'knapsack_1',
       '11WD7KWKN-20-EEW':'knapsack_2'}
CONFIGS=[('seven_units_small_grid_2024','60/50',30,[0.,.5,1.]),
         ('seven_units_eta58_40_mso40_2024','58/40',40,[0.,1.,3.])]

def main():
    tables={folder:pd.read_csv(ROOT/'results'/folder/'metrics.csv') for folder,*_ in CONFIGS}
    all_rows=pd.concat(tables.values(),ignore_index=True)
    limits={'normalized_mae':(0,all_rows.normalized_mae.max()),
            'online_share_error_pp':(0,all_rows.online_share_error_pp.abs().max()),
            'start_f1':(0,all_rows.start_f1.max())}
    specs=[('normalized_mae','MAE [% installierter Leistung]','RdYlGn_r','.2f'),
           ('online_share_error_pp','Abweichung An-Anteil [Prozentpunkte]','RdYlGn_r','+.1f'),
           ('start_f1','F1 der stundengenauen Starts\nStartanzahl: Modell / beobachtet','RdYlGn','.3f')]
    for folder,efficiency,mso,starts in CONFIGS:
        table=tables[folder]
        assert len(table)==63 and table.unit_id.nunique()==7
        out=ROOT/'results'/folder/'units'
        out.mkdir(parents=True,exist_ok=True)
        for uid,g in table.groupby('unit_id',sort=False):
            assert len(g)==9 and not g.duplicated(['online_adder','startup_hours']).any()
            for key in ['n_valid_hours','observed_online_hours','observed_starts']:
                assert g[key].nunique()==1
            np.testing.assert_allclose(g.start_f1,2*g.starts_same_hour/(g.modeled_starts+g.observed_starts))
            first=g.iloc[0]
            fig,axes=plt.subplots(1,3,figsize=(14.8,6.2))
            fig.subplots_adjust(left=.085,right=.96,bottom=.29,top=.79,wspace=.46)
            start_counts=g.pivot(index='online_adder',columns='startup_hours',values='modeled_starts').loc[[0,6,12],starts].to_numpy()
            for ax,(key,title,cmap,fmt) in zip(axes,specs):
                z=g.pivot(index='online_adder',columns='startup_hours',values=key).loc[[0,6,12],starts].to_numpy()
                assert np.isfinite(z).all()
                im=ax.imshow(np.abs(z) if key=='online_share_error_pp' else z,origin='lower',aspect='auto',cmap=cmap,vmin=limits[key][0],vmax=limits[key][1])
                ax.set_xticks([0,1,2],[f'{s:g}'.replace('.',',') for s in starts])
                ax.set_yticks([0,1,2],['0','6','12'])
                ax.set_xlabel('Startkosten [Volllaststunden]')
                ax.set_title(title,fontsize=10.5)
                if ax is axes[0]: ax.set_ylabel('Onlineaufschlag [€/MW Kapazität/An-h]')
                for (i,j),v in np.ndenumerate(z):
                    rgb=im.cmap(im.norm(abs(v) if key=='online_share_error_pp' else v))[:3]
                    color='white' if sum(rgb)/3<.5 else '#222'
                    if key=='start_f1':
                        ax.text(j,i+.13,format(v,fmt),ha='center',va='center',color=color,fontsize=12)
                        ax.text(j,i-.17,f'{int(start_counts[i,j])} / {int(first.observed_starts)}',
                                ha='center',va='center',color=color,fontsize=10)
                    else:
                        ax.text(j,i,format(v,fmt),ha='center',va='center',color=color,fontsize=12)
                cb=fig.colorbar(im,ax=ax,shrink=.85)
                if key=='online_share_error_pp': cb.set_label('|Abweichung| [pp]',fontsize=9)
            fig.suptitle(f'{first.unit_name} · Onlineaufschlag und Startkosten · 2024',fontsize=16)
            hours=f'{int(first.n_valid_hours):,}'.replace(',','.')
            observed=f'{int(first.observed_online_hours):,}'.replace(',','.')
            fig.text(.53,.145,
                f'{hours} bewertete Stunden · davon {observed} tatsächlich online · {int(first.observed_starts)} beobachtete Starts',
                ha='center',fontsize=11,fontweight='semibold')
            fig.text(.53,.055,
                f'Wirkungsgrade {efficiency} % · MSO {mso} % · Start/Stopp über MSO · An ab 10 MW\n'
                'Mittleres Panel: Zahlen mit Vorzeichen, Farbe nach Betrag der Abweichung · Einheitliche Skalen über alle 14 Einzelgrafiken',
                ha='center',fontsize=9)
            path=out/f'{SLUGS[uid]}_sensitivity_grid.png'
            buffer=io.BytesIO()
            fig.savefig(buffer,format='png',dpi=200)
            for attempt in range(4):
                try:
                    path.write_bytes(buffer.getvalue())
                    break
                except OSError:
                    if attempt==3: raise
                    time.sleep(.5)
            plt.close(fig)
            print(path.relative_to(ROOT),flush=True)

if __name__=='__main__': main()
