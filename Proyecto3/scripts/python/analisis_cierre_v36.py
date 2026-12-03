"""Reevaluación offline por cohortes. Jamás mezcla ajuste de sensibilidad ni servo U0.

M7: G=-A*tau*s*exp(-Ls)/(tau*s+1)^2 (hipótesis washout, DC nulo).
M8: G=-[(D+A)*tau*s+D]*exp(-Ls)/(tau*s+1)^2 (DC=-D).
Sus respuestas al escalón pueden disminuir y recuperarse. No son pruebas de
elasticidad, cambio de contacto ni una referencia angular calibrada.
"""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import least_squares,lsq_linear

import comparar_modelos as cm

ROOT=cm.ROOT
OUT=ROOT/'datos/modelado_v36/cierre_v36'
NEW=ROOT/'datos/validacion_seguridad'
R1='v36_sensor_corregido_u025_r1_20261202_220357.csv'
R2='v36_sensor_corregido_u025_r2_20261202_220819.csv'
TM='v36_sensor_corregido_u000_r1_20261202_215747.csv'


def promedio_recuperacion(a,b,tau,L):
    """Mean of x exp(-x), x=max(0,(t-L)/tau), with zero before L."""
    a,b=np.asarray(a),np.asarray(b)
    x=np.maximum((a-L)/tau,0);y=np.maximum((b-L)/tau,0)
    # Integral tau*[-(x+1)exp(-x)] evaluated at clipped endpoints.
    return tau*((x+1)*np.exp(-x)-(y+1)*np.exp(-y))/(b-a)


def ajustar_recuperacion(ensayos,tipo='M7',tau_fija=None):
    y=np.concatenate([e[2] for e in ensayos]);dur=min(e[1][-1] for e in ensayos)
    def matriz(tau,L):
        bloques=[]
        for j,(a,b,w,u) in enumerate(ensayos):
            cols=[-u*promedio_recuperacion(a,b,tau,L)]
            if tipo=='M8':cols.append(-u*cm.forma(a,b,tau,L))
            cols.append(-(a+b)/2)
            cols.extend(np.ones(len(a)) if j==i else np.zeros(len(a)) for i in range(len(ensayos)))
            bloques.append(np.array(cols).T)
        return np.vstack(bloques)
    def resolver(q,full=False):
        tau,L=(tau_fija,q[0]) if tau_fija is not None else q
        X=matriz(tau,L);beta=lsq_linear(X,y,bounds=(0,np.inf),tol=1e-11).x
        return (tau,L,beta,X) if full else X@beta-y
    fits=[]
    for tau in (.03,.12,.4,1.):
        for L in (0.,.15*dur,.5*dur):
            q=[L] if tau_fija is not None else [tau,L]
            fits.append(least_squares(resolver,q,bounds=([0] if tau_fija is not None else [.001,0],
                    [dur] if tau_fija is not None else [100*dur,dur]),max_nfev=500))
    fits=[f for f in fits if f.success]
    if not fits:raise ValueError('Recuperación no converge')
    fit=min(fits,key=lambda f:f.fun@f.fun)
    tau,L,beta,X=resolver(fit.x,True)
    p=dict(tipo=tipo,tau=float(tau),L=float(L),A=float(beta[0]),D=float(beta[1]) if tipo=='M8' else 0.,
           deriva=float(beta[2 if tipo=='M8' else 1]),validado=False,sin_freno=False,
           parametros_libres=len(beta)+(1 if tau_fija is not None else 2),sse=float(fit.fun@fit.fun),
           hipotesis='DC nulo impuesto' if tipo=='M7' else 'DC no negativo, sin régimen final para identificarlo',
           polos_rad_s=[-1/float(tau)]*2,
           ceros_rad_s=[-float(beta[1])/(float(tau)*(beta[0]+beta[1]))] if tipo=='M8' else [0.])
    for i in range(len(ensayos)):p[f'base_{i}']=float(beta[(3 if tipo=='M8' else 2)+i])
    jac=[X]
    for key,value in [('tau',tau),('L',L)]:
        if key=='tau' and tau_fija is not None:continue
        h=1e-5*max(.01,abs(value));l=max(.000001 if key=='tau' else 0.,value-h);r=value+h
        xl=matriz(l,L) if key=='tau' else matriz(tau,l)
        xr=matriz(r,L) if key=='tau' else matriz(tau,r)
        jac.append(((xr-xl)@beta/(r-l))[:,None])
    J=np.hstack(jac);norm=np.linalg.norm(J,axis=0);js=J/np.where(norm>0,norm,1)
    cond=float(np.linalg.cond(js))
    p['jacobiano']=dict(condicion_escalada=cond if np.isfinite(cond) else None,rango=int(np.linalg.matrix_rank(js)),columnas=J.shape[1])
    p['multinicios_sse']=sorted(float(f.fun@f.fun) for f in fits)
    return p


def predecir(p,e,base=None):
    if p['tipo'] not in ('M7','M8'):return cm.predecir(p,e,base)
    a,b,w,u=e;t=(a+b)/2
    if u!=.25:raise ValueError('Recuperación sólo explorada en U0.25')
    if base is None:base=float(np.mean((w+p['deriva']*t)[b<=0]))
    return base-p['deriva']*t-u*(p['A']*promedio_recuperacion(a,b,p['tau'],p['L'])+
                                  p['D']*cm.forma(a,b,p['tau'],p['L']))


def evaluar(p,e,ajuste=False):
    a,b,w,u=e;pred=predecir(p,e,p['base_0'] if ajuste else None);post=a>=0;error=(pred-w)[post]
    acf=float(np.corrcoef(error[:-1],error[1:])[0,1]) if len(error)>2 and np.std(error)>1e-10 else None
    return dict(metricas=cm.metricas(w[post],pred[post],(b-a)[post]),
                metricas_toda_ventana=cm.metricas(w,pred,b-a),
                t_s=((a+b)/2)[post].tolist(),real=w[post].tolist(),predicha=pred[post].tolist(),
                residuos=error.tolist(),acf1_por_pulso=acf)


def originales():
    return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((ROOT/'datos').rglob('*')) if p.is_file() and p.suffix in ('.csv','.txt')
            and not any(n in p.parts for n in ('comparacion_modelos','cierre_v36'))}


def resumen_captura(path):
    m,ev=cm.leer_ensayo(path);cm.validar_integridad(m,ev)
    e,d=cm.preparar_fisico(path,.25)
    aud=cm.auditar(path);old=cm.preparar_ensayo(path,.25)
    pares=set(zip(np.round(old[0],8),np.round(old[1],8)))
    rec=[i for i in d['intervalos'] if i['aceptado'] and (round(i['inicio_s'],8),round(i['fin_s'],8)) not in pares]
    grupos=[]
    import re
    for s in ev:
        x=re.search(r'# RPM_GRUPO t_us=(\d+).*?rpm=([\d.]+).*?valido=(\d+).*?cortos=(\d+)',s)
        if x:grupos.append(dict(t_s=int(x[1])/1e6,rpm=float(x[2]),valido=int(x[3]),cortos=int(x[4])))
    post=e[0]>=0
    ini=[s for s in ev if s.startswith('# RPM_INICIAL=')]
    raw=path.with_suffix('.txt').read_text(encoding='utf-8-sig')
    widths=re.findall(r'# SENSOR_ANCHOS cortos=(\d+)',raw)
    return e,dict(archivo=path.relative_to(ROOT).as_posix(),filas=len(m),auditor_original=aud,
        conteos_fisicos=dict(antes=int(sum(e[1]<=0)),despues=int(sum(post))),recuperados=rec,
        reconstruccion=d,grupos=grupos,rpm_inicial_evento=ini,
        minimo_post_rpm=float(min(e[2][post])*60/(2*np.pi)),ultima_post_rpm=float(e[2][post][-1]*60/(2*np.pi)),
        cortos_warm_final=grupos[-1]['cortos'] if grupos else None,
        cortos_consulta_final=int(widths[-1]) if widths else None,
        marcas=cm.diagnostico_marcas(path,d['origen_s']))


def ejecutar_cierre():
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'graficas').mkdir(exist_ok=True)
    huellas=originales()
    e1,a1=resumen_captura(NEW/R1);e2,a2=resumen_captura(NEW/R2)
    tm,ev=cm.leer_ensayo(NEW/TM);cm.validar_integridad(tm,ev)
    import re
    grupos=[]
    for s in ev:
        z=re.search(r'^# RPM_GRUPO .*?rpm=([\d.]+).*?valido=(\d+)',s)
        if z and z[2]=='1':grupos.append(float(z[1]))
    testmotor=dict(archivo=TM,filas=len(tm),grupos_validos=grupos,media_rpm=float(np.mean(grupos)),
                   servo_us=sorted({m['servo_us'] for m in tm}),es_control_U0_equivalente=False,
                   motivo='1200 us TESTMOTOR frente a 1225 us PILOTO, no contrafactual equivalente')
    previa=json.loads((ROOT/'datos/modelado_v36/comparacion_modelos/comparacion_modelos.json').read_text(encoding='utf-8'))
    modelos={}
    for tipo in ('M0','M1c','M2','M3','M4','M5','M6'):
        modelos[tipo]=cm.ajustar_candidato([e1],tipo,tau_min=float(np.median(e1[1]-e1[0])) if tipo=='M4' else 1e-6)
    # Original M1 transferred across conditions only as an explicit stress test.
    orig=previa['referencia_original']['ajuste']
    modelos['M1']=dict(tipo='M1',K=orig['K'],tau=orig['tau'],L=orig['L'],deriva=orig['deriva_rad_s2'],
                       sin_freno=False,por_nivel=False,validado=False,parametros_libres=0,
                       nota='Transferencia antes/después SIN reajustar; no pertenece al mismo dominio')
    for tipo in ('M7','M8'):modelos[tipo]=ajustar_recuperacion([e1],tipo)
    resultados={n:dict(identificacion=evaluar(p,e1,n!='M1'),seleccion=evaluar(p,e2)) for n,p in modelos.items()}
    inversa={}
    for tipo in ('M5','M7','M8'):
        p=cm.ajustar_candidato([e2],'M5') if tipo=='M5' else ajustar_recuperacion([e2],tipo)
        inversa[tipo]=dict(parametros=p,prediccion_R1=evaluar(p,e1))
    perfiles={tipo:[dict(tau=float(t),parametros=(p:=ajustar_recuperacion([e1],tipo,tau_fija=float(t))),
                          seleccion=evaluar(p,e2)['metricas']) for t in np.geomspace(.01,10,18)] for tipo in ('M7','M8')}
    # Phase-normalized candidate angles: only a diagnostic of periodicity, no calibration.
    marcas={}
    for name,e,info in ((R1,e1,a1),(R2,e2,a2)):
        phase=info['marcas']['periodos_por_fase_s']
        medias=np.array([np.mean(phase[str(i)]) for i in range(8)])
        marcas[name]=dict(fracciones_tiempo_por_fase=(medias/sum(medias)).tolist(),
                          amplitud_relativa=float((max(medias)-min(medias))/np.mean(medias)),
                          aviso='No son ángulos medidos: velocidad variable, ausencia de índice y referencia independiente.')
    f1=np.array(marcas[R1]['fracciones_tiempo_por_fase']);f2=np.array(marcas[R2]['fracciones_tiempo_por_fase'])
    alineaciones=[float(np.corrcoef(f1,np.roll(f2,k))[0,1]) for k in range(8)]
    # Residuals only on a fixed index defined by the pulse counter, not time interpolation.
    incidentes=[]
    for path in sorted(NEW.glob('*corregido*.csv')):
        try:
            m,events=cm.leer_ensayo(path)
            item=dict(archivo=path.name,filas=len(m),eventos=[s for s in events if any(x in s for x in ('DETENIDO','CAPTURA_INCOMPLETA'))])
            velocidades=[r['w']*60/(2*np.pi) for r in m if r['valido'] and not r['cota']]
            item['max_rpm_nominal']=float(max(velocidades)) if velocidades else None
            try:cm.validar_integridad(m,events);item['integridad']='sin_fallo_registrado'
            except ValueError as ex:item['integridad']=str(ex)
        except ValueError as ex:item=dict(archivo=path.name,integridad=str(ex))
        item['entra_ajuste']=path.name==R1
        item['entra_seleccion']=path.name==R2
        incidentes.append(item)
    informe=dict(validado=False,cohortes=dict(antes=previa['archivos'],despues=dict(identificacion=[R1],seleccion=[R2],diagnostico=[TM])),
                  capturas=[a1,a2],testmotor=testmotor,parametros=modelos,resultados=resultados,
                  sensibilidad_invertir_repeticiones=inversa,perfiles_tau=perfiles,marcas=marcas,
                  correlaciones_fase_desplazamientos=alineaciones,incidentes=incidentes,
                  aviso='R2 participa en selección; ni validación nueva independiente ni parámetros de control físicos.',
                  versiones=previa['versiones'])
    cm.guardar_json(OUT/'reevaluacion_modelos.json',informe)
    cm.guardar_json(OUT/'manifest_originales.json',huellas)
    with (OUT/'resumen_modelos_nuevos.csv').open('w',encoding='utf-8',newline='') as f:
        fields=['modelo','K_o_A','D','tau','L','deriva','parametros','rmse_id','mae_id','rmse_seleccion','mae_seleccion','r2_seleccion','max_seleccion','sesgo_seleccion']
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for n,p in modelos.items():
            a=resultados[n]['identificacion']['metricas'];b=resultados[n]['seleccion']['metricas']
            writer.writerow(dict(modelo=n,K_o_A=p.get('A',p.get('K',p.get('K_0.25'))),D=p.get('D'),tau=p['tau'],L=p['L'],
                deriva=p['deriva'],parametros=p['parametros_libres'],rmse_id=a['rmse'],mae_id=a['mae'],
                rmse_seleccion=b['rmse'],mae_seleccion=b['mae'],r2_seleccion=b['r2'],max_seleccion=b['max_abs'],sesgo_seleccion=b['sesgo']))
    graficas(informe,e1,e2)
    documento(informe)
    if originales()!=huellas:raise RuntimeError('Cambió una captura original')
    print('Reevaluación por cohortes guardada; ningún modelo validado.')
    return informe


def graficas(informe,e1,e2):
    def save(fig,name):fig.tight_layout();fig.savefig(OUT/'graficas'/name,dpi=170);plt.close(fig)
    fig,axes=plt.subplots(2,2,figsize=(11,7))
    for j,(e,n) in enumerate(((e1,R1),(e2,R2))):
        a,b,w,u=e;t=(a+b)/2
        axes[0,j].errorbar(t,w,xerr=(b-a)/2,fmt='k.',label='Real nominal; intervalo físico')
        for name in ('M0','M1','M2','M3','M5','M7','M8'):
            p=informe['parametros'][name];pred=predecir(p,e,p['base_0'] if j==0 and name!='M1' else None)
            axes[0,j].plot(t,pred,'--',label=name,lw=1)
            post=a>=0;axes[1,j].plot(t[post],(pred-w)[post],'.--',label=name)
        axes[0,j].set(title=f'U0.25 post sensibilidad R{j+1}',ylabel='ω nominal [rad/s]',xlabel='t [s]');axes[0,j].legend(fontsize=6,ncol=2)
        axes[1,j].axhline(0,color='k');axes[1,j].set(xlabel='t [s]',ylabel='Predicha - real [rad/s]');axes[1,j].grid(alpha=.3)
    save(fig,'nuevos_modelos_residuos.png')
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for ax,cap in zip(axes,informe['capturas']):
        for fase,vs in cap['marcas']['periodos_por_fase_s'].items():ax.scatter([int(fase)]*len(vs),1000*np.array(vs))
        ax.set(title=Path(cap['archivo']).stem,xlabel='pulsos módulo 8 (índice relativo)',ylabel='Periodo previo [ms]',xticks=range(8))
    save(fig,'periodicidad_nueva.png')
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for name,ps in informe['perfiles_tau'].items():
        axes[0].semilogx([x['tau'] for x in ps],[x['parametros']['sse'] for x in ps],'.-',label=name)
        axes[1].semilogx([x['tau'] for x in ps],[x['seleccion']['rmse'] for x in ps],'.-',label=name)
    axes[0].set(xlabel='Tau fijada [s]',ylabel='SSE ID perfilada');axes[1].set(xlabel='Tau fijada [s]',ylabel='RMSE selección [rad/s]')
    for ax in axes:ax.legend();ax.grid(alpha=.3)
    save(fig,'perfiles_recuperacion.png')
    fig,ax=plt.subplots(figsize=(7,3.3))
    names=list(informe['resultados']);x=np.arange(len(names))
    for j,g in enumerate(('identificacion','seleccion')):ax.bar(x+(j-.5)*.35,[informe['resultados'][n][g]['metricas']['rmse'] for n in names],.35,label=g)
    ax.set(xticks=x,xticklabels=names,ylabel='RMSE post [rad/s]');ax.legend();save(fig,'metricas_nuevas.png')


def documento(r):
    tabla='| Modelo | Tau s | L s | RMSE ID | RMSE selección | MAE selección |\n|---|---:|---:|---:|---:|---:|\n'
    for n,p in r['parametros'].items():
        a=r['resultados'][n]['identificacion']['metricas'];b=r['resultados'][n]['seleccion']['metricas']
        tabla+=f"| {n} | {p['tau']:.5g} | {p['L']:.5g} | {a['rmse']:.4f} | {b['rmse']:.4f} | {b['mae']:.4f} |\n"
    text=f'''# Reevaluación matemática por cohortes V3.6

## Evidencia y separación

Los cuatro ensayos aprobados anteriores y su comparación se conservan en
`../comparacion_modelos/`. No se sobrescriben ni se mezclan con el ajuste
posterior a la corrección de sensibilidad. Sus velocidades iniciales y el
estado del sensor son diferentes. Se conserva la consigna como metadato;
no se sustituye por ella la velocidad medida.

TESTMOTOR `{TM}` tiene {r['testmotor']['filas']} filas, seis grupos válidos,
media de velocidades por revolución {r['testmotor']['media_rpm']:.3f} RPM y
servo a 1200 us. PILOTO preposiciona a 1225 us. La diferencia de velocidad no
puede atribuirse exclusivamente a sensibilidad, reset o frenado residual:
el punto de servo y el protocolo cambian. No se usa TESTMOTOR como contrafactual U0.

R1 tiene 106 filas, 18 previos y 6 posteriores; R2 tiene 113 filas, 17 previos y
6 posteriores físicos (auditor original: 5). Se recupera el primer intervalo
posterior de R2, que no cruza ESCALON pero inicia antes de la primera fila ACTIVE.
Los dos intervalos cruzados se excluyen. Velocidades mínimas nominales
{r['capturas'][0]['minimo_post_rpm']:.2f}/{r['capturas'][1]['minimo_post_rpm']:.2f} RPM y
últimas bajo frenado {r['capturas'][0]['ultima_post_rpm']:.2f}/{r['capturas'][1]['ultima_post_rpm']:.2f} RPM.
Los eventos iniciales son 69.04 y 69.12 RPM; R1 presenta cero transiciones cortas
en los grupos WARM y R2 seis, ocho según SENSOR? posterior. Son transiciones
digitales cortas, no necesariamente pulsos contados falsos. No se elimina su
evidencia ni se relaja la calidad: ambas capturas no registran huecos, descartes
ni pérdidas, pero ello no garantiza geometría ni independencia del ruido.

R1 se usa para identificación y R2 para selección. La inversión R2→R1 sólo
diagnostica variabilidad y no crea validación independiente. Todos los
archivos originales tienen huellas SHA256 en `manifest_originales.json`.
El inventario de incidencias del JSON conserva las capturas incompletas y
abortadas, incluida `220648` por LIMITE_RPM_SUPERADO (~133.93 RPM).
No se retocan CSV/TXT para hacerlos aceptables.

## Candidatos y resultados

Se reutilizan M0–M6. Con un único nivel, M1c, M5 y M6 son estructuras equivalentes;
M6 no identifica una dependencia de ganancia con U. M1 conserva parámetros del
modelo anterior y sólo ancla la base con el tramo previo nuevo: es una prueba
de transferencia entre condiciones, no un ajuste comparable al dominio anterior.
Las bases de los otros modelos se estiman en R1; en R2 se anclan exclusivamente
con datos previos y deriva congelada. Las métricas principales son post-freno.

{tabla}

En R1, M5 estima K={r['parametros']['M5']['K']:.4f},
Tau={r['parametros']['M5']['tau']:.5g} s y L={r['parametros']['M5']['L']:.4f} s:
el rango de su jacobiano es {r['parametros']['M5']['jacobiano']['rango']}/5,
por lo que la aparente dinámica rápida no queda identificada.
M7 estima A={r['parametros']['M7']['A']:.4f}, Tau={r['parametros']['M7']['tau']:.4f} s,
L={r['parametros']['M7']['L']:.4f} s. M8 lleva D a
{r['parametros']['M8']['D']:.3g}: agregar ganancia permanente no encuentra respaldo
en este ajuste, sin demostrar físicamente que D sea cero.
Al invertir las repeticiones, M7 estima Tau=
{r['sensibilidad_invertir_repeticiones']['M7']['parametros']['tau']:.4f} s,
L={r['sensibilidad_invertir_repeticiones']['M7']['parametros']['L']:.4f} s y predice R1
con RMSE={r['sensibilidad_invertir_repeticiones']['M7']['prediccion_R1']['metricas']['rmse']:.4f} rad/s.
La buena descripción de una sola curva no se traslada a la otra repetición.

M7 agrega una hipótesis de recuperación sin aumentar la cantidad de parámetros
respecto a M5: G(s)=-A tau s exp(-Ls)/(tau s+1)^2. La respuesta unitaria es
-(t-L)/tau exp(-(t-L)/tau) A H(t-L). Es un filtro de lavado, DC cero impuesto,
no una prueba de que el freno pierda toda acción en régimen.

M8 permite acción permanente: G(s)=-[(D+A)tau s+D]exp(-Ls)/(tau s+1)^2,
con A,D>=0. Su escalón es -D(1-exp(-x))-A x exp(-x), x=(t-L)/tau>=0.
Ambos tienen polos dobles -1/tau; M7 tiene cero en 0 y M8 en
-D/[(D+A)tau]. La ecuación para la pérdida de velocidad z es
tau² z''+2tau z'+z=(D+A)tau u'(t-L)+D u(t-L).
Representan formas de respuesta compatibles con recuperación; sus ceros
no identifican un mecanismo mecánico. Los promedios se integran analíticamente
en cada intervalo, sin usar cotas ni interpolar mediciones para el ajuste.

Sólo seis periodos posteriores por repetición permiten estimar muy pocos rasgos.
M7/M8 tienen cinco/seis parámetros incluyendo base y deriva. M8 consume un
grado adicional sin varias vueltas en régimen; su ganancia DC puede quedar
en una frontera y su magnitud es incierta. No se agrega un segundo retardo,
ángulos libres ni otro polo: harían el problema aún menos identificable.
Se exportan condición/rango del jacobiano conjunto, multinicios, perfiles Tau,
residuos, métricas y sensibilidad al invertir las repeticiones. No se interpretan
los perfiles ni las condiciones locales como intervalos de confianza: no hay
suficientes repeticiones independientes para una incertidumbre estadística fiable.
R² puede ser negativo y su valor con seis puntos no valida una estructura.

## Sensor y alcance causal

El agrupamiento módulo 8 muestra estructura periódica previa. Las fracciones
de tiempo por fase y correlaciones para ocho desplazamientos circulares están
en el JSON. Esas fracciones NO son ángulos medidos: mezclan separación de
marcas, velocidad intra-vuelta, detección de flancos y ruido. El contador se
reinicia, pero no marca un índice angular absoluto entre repeticiones.
Seleccionar el desplazamiento de mayor correlación es descriptivo y optimista.
Sin referencia independiente no se corrige la calibración ni se divide la
respuesta de frenado por una geometría estimada de las mismas capturas.
La media por vuelta atenúa desigualdad angular si se observa una marca por
sector, pero introduce casi una vuelta de ventana; hay demasiado pocas vueltas
durante un segundo de frenado para reconstruir el transitorio y la geometría.

Ambas curvas muestran reducción y recuperación bajo U constante. Eso cuestiona
un primer orden monótono. Las respuestas de lavado pueden describirlo, pero
el tiempo y profundidad del mínimo varían entre R1 y R2. No queda identificado
un modelo dinámico con precisión defendible para control físico. Un RMSE
menor entre candidatos elegidos sobre R2 no cambia esa conclusión.

## Siguiente paso y reproducción

Se requiere referencia de velocidad/ángulo independiente, marcas indexadas,
control U0 con preposición 1225 us y mismo protocolo, más repeticiones en orden
alternado y observación segura de varias vueltas tras el transitorio. Toda
captura nueva requiere una autorización física posterior; no se ejecutó ninguna.
La simulación del controlador se presenta separada con parámetros hipotéticos.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& ..\\build\\venv\\Scripts\\python.exe scripts\\python\\comparar_modelos.py --cierre
& ..\\build\\venv\\Scripts\\python.exe scripts\\python\\simular_controladores_v36.py
```
'''
    (OUT/'REEVALUACION_MATEMATICA.md').write_text(text,encoding='utf-8')


if __name__=='__main__':ejecutar_cierre()
