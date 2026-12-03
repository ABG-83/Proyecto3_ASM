"""Informe de integridad e intervalos. No identifica ni autoriza actuadores."""
import argparse
import json
from pathlib import Path

from leer_ensayo import leer_ensayo, validar_integridad
from identificar_modelo import instante_escalon


def auditar(archivo):
    muestras,eventos=leer_ensayo(archivo)
    problemas=[]
    try:
        validar_integridad(muestras,eventos)
    except ValueError as exc:
        problemas.append(str(exc))
    antes=despues=cruzados=0
    try:
        origen,i0=instante_escalon(muestras,eventos)
        u,pwm=muestras[i0]['u'],muestras[i0]['pwm']
        vistos=set();segmento=muestras[0]['t'];anterior=None
        for m in muestras:
            if anterior and any(m.get(k)!=anterior.get(k) for k in ('estado','u','pwm')):
                segmento=m['t']
            anterior=m
            if not m['nueva'] or 't_pulso' not in m or m['t_pulso'] in vistos:
                continue
            vistos.add(m['t_pulso'])
            fin=m['t_pulso'];inicio=fin-m['periodo_s']
            if m['pwm']!=pwm:
                continue
            if inicio<origen<fin:
                cruzados+=1
            elif inicio<segmento-1e-9:
                continue
            elif fin<=origen+1e-9 and inicio>=origen-2-1e-9 and m['u']==0 and m['estado'] in ('WARM','FREE'):
                antes+=1
            elif inicio>=origen-1e-9 and m['estado']=='ACTIVE' and m['u']==u:
                despues+=1
        if antes<2 or despues<4:
            problemas.append('Se requieren al menos 2 intervalos completos antes y 4 despues')
    except ValueError as exc:
        problemas.append(str(exc))
    return dict(archivo=str(archivo),filas=len(muestras),intervalos_antes=antes,
        intervalos_despues=despues,intervalos_cruzados_excluidos=cruzados,
        apta_para_identificacion=not problemas,problemas=problemas,
        nota='Conteos de intervalos medidos; las cotas no son observaciones nuevas')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archivo',type=Path)
    args=p.parse_args()
    try:
        informe=auditar(args.archivo)
    except (ValueError,OSError) as exc:
        p.exit(1,f'Error: {exc}\n')
    print(json.dumps(informe,ensure_ascii=False,indent=2))
    if not informe['apta_para_identificacion']:
        p.exit(1)


if __name__=='__main__':
    main()
