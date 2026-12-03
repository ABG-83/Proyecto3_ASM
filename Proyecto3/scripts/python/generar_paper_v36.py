"""Regenera tablas y figuras del paper desde JSON reales y simulados separados."""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from analisis_cierre_v36 import OUT,ROOT,R1,R2


def generar():
    paper=ROOT/'documentacion/paper';gen=paper/'generados';gen.mkdir(exist_ok=True)
    figs=paper/'figuras';figs.mkdir(exist_ok=True)
    new=json.loads((OUT/'reevaluacion_modelos.json').read_text(encoding='utf-8'))
    sim=json.loads((OUT/'simulacion_controladores.json').read_text(encoding='utf-8'))
    old=json.loads((ROOT/'datos/modelado_v36/comparacion_modelos/comparacion_modelos.json').read_text(encoding='utf-8'))
    def table(name,caption,header,rows,foot='',label=''):
        s='\\begin{table}[tb]\n\\centering\n\\caption{'+caption+'}\\label{'+label+'}\n'
        s+='\\begin{tabular}{'+'l'+'r'*(len(header)-1)+'}\\hline\n'+' & '.join(header)+'\\\\\\hline\n'
        s+=''.join(' & '.join(row)+'\\\\\n' for row in rows)
        s+='\\hline\\end{tabular}\n'+foot+'\n\\end{table}\n'
        (gen/name).write_text(s,encoding='utf-8')
    table('modelos_previos.tex','Cohorte anterior: RMSE post-freno [rad/s].',
          ['Modelo','Ident.','Selección'],[[n,f"{old['resultados'][n]['identificacion']['conjunto']['rmse']:.3f}",f"{old['resultados'][n]['seleccion']['conjunto']['rmse']:.3f}"]
          for n in ['M0','M1','M1c','M2','M3','M4','M5','M6']],
          '\\par\\footnotesize M5 sólo U0.25; demás modelos ambos niveles.',label='tab:anteriores')
    table('modelos_nuevos.tex','Cohorte posterior U0.25: errores post-freno [rad/s].',
          ['Modelo','RMSE R1','RMSE R2','MAE R2'],[[n,
          f"{new['resultados'][n]['identificacion']['metricas']['rmse']:.3f}",
          f"{new['resultados'][n]['seleccion']['metricas']['rmse']:.3f}",
          f"{new['resultados'][n]['seleccion']['metricas']['mae']:.3f}"] for n in ['M0','M1','M2','M3','M4','M5','M6','M7','M8']],
          '\\par\\footnotesize M1 se transfiere sin reajuste. M1c equivale a M5 aquí.',label='tab:nuevos')
    nominal='fopdt_K8.0_T0.4_L0.12'
    rows=[]
    for n in ('OA_U0','OA_FF','P','PI','PID'):
        x=next(x for x in sim['metricas'] if x['planta']==nominal and x['controlador']==n and x['marcas']=='uniformes')
        rows.append([n.replace('_',r'\_'),f"{x['rmse']:.3f}",f"{x['IAE']:.3f}",f"{x['ISE']:.3f}",f"{x['ITAE']:.3f}"])
    table('control_simulado.tex','Simulación nominal: error verdadero, t de 1 a 16 s.',
          ['Control','RMSE','IAE','ISE','ITAE'],rows,label='tab:control')
    with plt.rc_context({'font.size':10,'legend.fontsize':8,'axes.titlesize':10}):
        fig,axes=plt.subplots(1,2,figsize=(7,2.55))
        for name,color in [('R1','C0'),('R2','C1')]:
            r=new['resultados']['M7']['identificacion' if name=='R1' else 'seleccion']
            axes[0].scatter(r['t_s'],r['real'],label=f'{name} real nominal',s=19,color=color)
            axes[0].plot(r['t_s'],r['predicha'],'--',label=f'{name} predicción M7',color=color)
        axes[0].set(xlabel='t desde orden [s]',ylabel='ω [rad/s]',title='Bajo U0.25 constante')
        axes[0].legend(fontsize=6)
        for name,info in zip(('R1','R2'),new['capturas']):
            phase=info['marcas']['periodos_por_fase_s']
            medias=np.array([np.mean(phase[str(i)])*1000 for i in range(8)])
            axes[1].plot(range(8),medias,'.-',label=f'{name}, índice relativo')
        axes[1].set(xlabel='Contador módulo 8',ylabel='Periodo previo medio [ms]',xticks=range(8),title='Sin índice angular absoluto')
        axes[1].legend(fontsize=6);fig.tight_layout();fig.savefig(figs/'evidencia_v36.png',dpi=220);plt.close(fig)
        fig,axes=plt.subplots(1,2,figsize=(7,2.55))
        for n in ('OA_FF','P','PI','PID'):
            s=sim['series'][nominal+'/uniformes/'+n]
            axes[0].plot(s['t'],s['w'],label=n.replace('_',' '))
            axes[1].plot(s['t'],s['u'],label=n.replace('_',' '))
        axes[0].plot(s['t'],s['r'],'k:',label='r supuesta')
        axes[0].set(xlabel='t [s]',ylabel='ω simulada [rad/s]',title='Planta nominal hipotética');axes[0].legend(fontsize=6,ncol=2)
        axes[1].set(xlabel='t [s]',ylabel='u',title='Freno unilateral, u máx. supuesto 0.25');axes[1].legend(fontsize=6)
        fig.tight_layout();fig.savefig(figs/'control_exploratorio_v36.png',dpi=220);plt.close(fig)
    print('Tablas y figuras del paper regeneradas desde resultados separados.')


if __name__=='__main__':generar()
