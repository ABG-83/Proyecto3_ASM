"""P/PI/PID exploratorios, con hipótesis explícitas; no emite comandos físicos.

Estas plantas NO son identificaciones experimentales. Los órdenes de magnitud
permiten estudiar consecuencias de incertidumbre y de un actuador unilateral.
"""
import csv
import json
from collections import deque

import control as ct
import matplotlib.pyplot as plt
import numpy as np

from comparar_modelos import guardar_json
from analisis_cierre_v36 import OUT
from disenar_controlador import c2d_zoh_retardo,controlador_z

TS=.020
DT=.001
UMAX=.25  # límite EXPLORATORIO para el único nivel de la cohorte nueva
TF=.06
SENSOR_DELTA=.11  # referencia redondeada de periodos, no geometría calibrada
W0=69.04*2*np.pi/60


def ganancias():
    K,tau,L=8.,.4,.12  # SUPUESTOS de diseño, no parámetros experimentales
    theta=L+SENSOR_DELTA+.005+TS/2
    lam=max(1.,4*theta)  # banda deliberadamente lenta para explorar retardo
    kp=tau/(K*(lam+theta));ti=min(tau,4*(lam+theta))
    return dict(P=dict(kp=kp,ki=0.,kd=0.),PI=dict(kp=kp,ki=kp/ti,kd=0.),
                PID=dict(kp=kp,ki=kp/ti,kd=kp*tau/4)),dict(K=K,tau=tau,L=L,theta=theta,lambda_s=lam,Ti=ti,Td_pid=tau/4,Tf=TF)


def paso_control(w,ref,g,estado,ts=TS,umax=UMAX):
    """Derivative on measurement, inverse error and conditional anti-windup."""
    I,df,prev=estado;e=w-ref;alpha=TF/(TF+ts)
    df=alpha*df+(1-alpha)*(w-prev)/ts
    base=g['kp']*e+g['kd']*df
    nxt=float(np.clip(I+g['ki']*e*ts,0,umax))
    raw=base+nxt
    if 0<=raw<=umax or raw>umax and e<0 or raw<0 and e>0:I=nxt
    return float(np.clip(base+I,0,umax)),(I,df,w)


def referencia(t,inalcanzable=False):
    if inalcanzable:return W0+.5
    descenso=min(max((t-1)/2,0),1);regreso=min(max((t-12)/2,0),1)
    return W0-descenso+regreso


def metricas_control(t,r,w,u,inalcanzable=False):
    e=w-r;active=t>=1;tt=t[active]-1;ee=e[active]
    plateau=(t>=3)&(t<12);objetivo=W0-1
    asentamiento=None
    if not inalcanzable:
        idx=np.flatnonzero(plateau);bad=idx[np.abs(w[idx]-objetivo)>.02]
        start=idx[0] if not len(bad) else bad[-1]+1
        if start<=idx[-1]:asentamiento=float(t[start]-3)
    return dict(rmse=float(np.sqrt(np.mean(ee**2))),IAE=float(np.trapezoid(abs(ee),tt)),
                ISE=float(np.trapezoid(ee**2,tt)),ITAE=float(np.trapezoid(tt*abs(ee),tt)),
                sobreimpulso_frenado_pct=float(max(0,objetivo-min(w[plateau]))*100) if not inalcanzable else None,
                asentamiento_2pct_s=asentamiento,saturacion_superior_pct=float(100*np.mean(u[active]>=UMAX-1e-9)),
                saturacion_inferior_pct=float(100*np.mean(u[active]<=1e-9)),
                error_final=float(np.mean(e[t>=15])),
                nota_asentamiento='Desde fin de rampa t=3, banda 0.02 rad/s sobre caída de 1 rad/s, sostenida hasta t<12. None=no logrado/no aplicable.')


def simular(planta,nombre,g=None,marcas='uniformes',inalcanzable=False,tfin=16.,dt=DT):
    """1 ms integration, optical events, 5 ms delivery, 20 ms held feedback.

    Each output speed is Δθ_nominal/Δt_raw. Bounds/absence are never new
    measurements. Eight angle weights are hypothetical, not calibrated marks.
    """
    if dt<=0 or abs(TS/dt-round(TS/dt))>1e-8:raise ValueError('dt debe dividir Ts')
    if marcas not in ('uniformes','irregulares'):raise ValueError('Marcas desconocidas')
    weights=np.ones(8) if marcas=='uniformes' else np.array([1.10,.90,1.05,.95,1.12,.88,1.08,.92])
    theta=0.;sector=0;angnom=2*np.pi/8;threshold=angnom*weights[0]
    last_raw=0.;ultimo_recibido=0.;held=W0;period=angnom/W0
    arrival=deque();delay=deque([0.]*round(planta['L']/dt))
    decay=np.exp(-dt/planta['tau'])
    v=h=0.;u=0.;state=(0.,0.,W0);control_step=round(TS/dt)
    T=[];R=[];W=[];WM=[];U=[];II=[];AGE=[];eventos=0
    for k in range(round(tfin/dt)+1):
        t=k*dt
        while arrival and arrival[0][0]<=t+1e-12:
            _,raw,new=arrival.popleft();held=new;ultimo_recibido=raw;eventos+=1
        ref=referencia(t,inalcanzable)
        if k%control_step==0:
            if nombre=='OA_U0':u=0.
            elif nombre=='OA_FF':u=float(np.clip((W0-ref)/8.,0,UMAX))
            else:u,state=paso_control(held,ref,g,state,umax=UMAX)
        delay.append(u);ud=delay.popleft()
        z=planta.get('K',0.)*v if planta['tipo']=='FOPDT' else planta['D']*v+planta['A']*(v-h)
        w=max(0.,W0-z)
        T.append(t);R.append(ref);W.append(w);WM.append(held);U.append(u);II.append(state[0]);AGE.append(t-ultimo_recibido)
        # Exact individual first-order updates; cascade uses prior v (dt convergence checked).
        h=h*decay+v*(1-decay);v=v*decay+ud*(1-decay)
        oldtheta=theta;theta+=w*dt
        if theta>=threshold:
            raw=t+dt*(threshold-oldtheta)/max(theta-oldtheta,1e-15)
            raw=np.ceil(raw/.001-1e-10)*.001  # 1 ms sensor timer quantization
            period=raw-last_raw
            if period>0:arrival.append((raw+.005,raw,angnom/period))
            last_raw=raw;sector+=1;threshold+=angnom*weights[sector%8]
    t,r,w,wm,u,I,age=map(np.asarray,(T,R,W,WM,U,II,AGE))
    met=metricas_control(t,r,w,u,inalcanzable)
    met.update(actualizaciones_sensor=eventos,max_edad_s=float(max(age)),
               integral_max=float(max(I)),min_rpm=float(min(w)*60/(2*np.pi)),max_rpm=float(max(w)*60/(2*np.pi)),
               cruza_limites_provisionales=bool(min(w)*60/(2*np.pi)<30 or max(w)*60/(2*np.pi)>120))
    # No model switch to motor-off on a crossing: flag invalid comparison instead.
    idx=np.arange(0,len(t),control_step)
    return dict(metricas=met,series={k:a[idx].tolist() for k,a in zip(('t','r','w','w_medida','u','I','edad_s'),(t,r,w,wm,u,I,age))})


def familia():
    modelos=[]
    for K in (4.,8.,12.):
        for tau in (.2,.4,.8):
            for L in (0.,.12,.35):
                modelos.append(dict(id=f'fopdt_K{K}_T{tau}_L{L}',tipo='FOPDT',K=K,tau=tau,L=L))
    for D,A,tau,L in ((4.,12.,.25,.12),(8.,8.,.4,.35),(0.,16.,.3,.12)):
        modelos.append(dict(id=f'rec_D{D}_A{A}_T{tau}_L{L}',tipo='recuperacion',D=D,A=A,tau=tau,L=L))
    return modelos


def transferencia(p):
    if p['tipo']=='FOPDT':return ct.tf([p['K']],[p['tau'],1])
    return ct.tf([(p['D']+p['A'])*p['tau'],p['D']],[p['tau']**2,2*p['tau'],1])


def pares_complejos(vals):return [[float(complex(v).real),float(complex(v).imag)] for v in vals]


def analisis_lineal(p,g):
    H=transferencia(p)
    # Constant-speed, uniform-mark surrogate of interval average + asynchronous
    # hold: mean delay Δ/2+Δ/2 plus 5 ms detection. Actual loop is time varying.
    L=p['L']+SENSOR_DELTA+.005
    Hz=c2d_zoh_retardo(H,TS,L)
    C=controlador_z(g,ts=TS,tf=TF)
    if not isinstance(C,ct.TransferFunction):C=ct.tf([float(C)],[1],TS)
    closed=ct.feedback(ct.series(ct.ss(C),Hz),1)
    poles=ct.poles(closed);maxp=float(max(abs(poles)))
    s=ct.tf([1,0],[1]);Cc=g['kp']+g['ki']/s+g['kd']*s/(TF*s+1)
    # Only the input/output margin calculation removes exact origin factors;
    # internal closed-loop state poles above are intentionally NOT minimized.
    num,den=ct.pade(L,3);loop=ct.minreal(Cc*H*ct.tf(num,den),verbose=False)
    gm,pm,wg,wc=ct.margin(loop)
    finite=lambda x:float(x) if np.isfinite(x) else None
    return dict(polos_planta=pares_complejos(ct.poles(H)),ceros_planta=pares_complejos(ct.zeros(H)),
                polos_controlador_z=pares_complejos(ct.poles(C)),ceros_controlador_z=pares_complejos(ct.zeros(C)),
                polos_lazo_cerrado_z=pares_complejos(poles),ceros_lazo_cerrado_z=pares_complejos(ct.zeros(closed)),
                max_modulo_polo=maxp,estable_sustituto=maxp<1-1e-8,
                margen_ganancia_pade3=finite(gm),margen_fase_grados_pade3=finite(pm),wc_rad_s=finite(wc),
                retardo_equivalente_s=L,nota='Estabilidad local LTI aproximada; no prueba del lazo asincrónico saturado. None=margen no finito.')


def ejecutar():
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'graficas').mkdir(exist_ok=True)
    gs,supuestos=ganancias();plantas=familia();resultados=[];lineales={};series={}
    nominal=next(p for p in plantas if p.get('K')==8 and p['tau']==.4 and p['L']==.12)
    for p in plantas:
        for nombre in ('OA_U0','OA_FF','P','PI','PID'):
            if nombre in gs:lineales[p['id']+'/'+nombre]=analisis_lineal(p,gs[nombre])
            for marks in ('uniformes','irregulares'):
                r=simular(p,nombre,gs.get(nombre),marks)
                resultados.append(dict(planta=p['id'],controlador=nombre,marcas=marks,**r['metricas']))
                if p==nominal or p['tipo']=='recuperacion':series[p['id']+'/'+marks+'/'+nombre]=r['series']
    imposible=simular(nominal,'PI',gs['PI'],inalcanzable=True)
    convergence=[]
    for dt in (.002,.001,.0005):
        r=simular(nominal,'PI',gs['PI'],dt=dt);convergence.append(dict(dt=dt,metricas=r['metricas']))
    robustez={}
    for n in ('OA_U0','OA_FF','P','PI','PID'):
        rs=[r for r in resultados if r['controlador']==n]
        robustez[n]=dict(rmse_min=min(r['rmse'] for r in rs),rmse_max=max(r['rmse'] for r in rs),
                         IAE_max=max(r['IAE'] for r in rs),casos=len(rs),
                         asentados=sum(r['asentamiento_2pct_s'] is not None for r in rs),
                         cruces_limites=sum(r['cruza_limites_provisionales'] for r in rs))
    salida=dict(simulacion_exploratoria=True,parametros_experimentales=False,ganancias_fisicas_autorizadas=False,
                supuestos=supuestos,ganancias=gs,umax_exploratorio=UMAX,Ts=TS,dt=DT,Tf=TF,
                plantas=plantas,analisis_lineal=lineales,metricas=resultados,robustez=robustez,
                caso_inalcanzable=imposible,convergencia_dt=convergence,series=series)
    guardar_json(OUT/'simulacion_controladores.json',salida)
    with (OUT/'metricas_controladores.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(resultados[0]));writer.writeheader();writer.writerows(resultados)
    figuras(salida,nominal)
    documentar(salida,nominal)
    print('Simulación exploratoria finalizada, sin ganancias autorizadas para hardware.')
    return salida


def figuras(r,nominal):
    def save(fig,name):fig.tight_layout();fig.savefig(OUT/'graficas'/name,dpi=170);plt.close(fig)
    fig,axes=plt.subplots(2,1,figsize=(8,6),sharex=True)
    for n in ('OA_U0','OA_FF','P','PI','PID'):
        s=r['series'][nominal['id']+'/uniformes/'+n]
        axes[0].plot(s['t'],s['w'],label=n);axes[1].plot(s['t'],s['u'],label=n)
    axes[0].plot(s['t'],s['r'],'k:',label='referencia hipotética');axes[0].set(ylabel='ω verdadera simulada [rad/s]',title='SIMULACIÓN EXPLORATORIA: planta nominal supuesta')
    axes[1].set(xlabel='t [s]',ylabel='u unilateral');axes[0].legend(ncol=3,fontsize=8);axes[1].set_ylim(-.01,.27)
    save(fig,'control_nominal.png')
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    names=('OA_U0','OA_FF','P','PI','PID')
    axes[0].boxplot([[x['rmse'] for x in r['metricas'] if x['controlador']==n] for n in names],tick_labels=names)
    axes[1].boxplot([[x['IAE'] for x in r['metricas'] if x['controlador']==n] for n in names],tick_labels=names)
    axes[0].set(ylabel='RMSE simulado [rad/s]');axes[1].set(ylabel='IAE simulado [rad]')
    fig.suptitle('60 escenarios por controlador; conjunto hipotético, no distribución estadística')
    save(fig,'robustez_exploratoria.png')
    fig,axes=plt.subplots(2,1,figsize=(8,6),sharex=True)
    s=r['series'][nominal['id']+'/irregulares/PI']
    axes[0].plot(s['t'],s['w'],label='ω verdadera simulada');axes[0].step(s['t'],s['w_medida'],where='post',label='Sensor nominal/asíncrono supuesto',alpha=.7)
    axes[0].set(ylabel='rad/s',title='SIMULACIÓN: marcas hipotéticas desiguales, PI');axes[0].legend(fontsize=8)
    axes[1].plot(s['t'],s['u'],label='u');axes[1].plot(s['t'],s['I'],label='I limitada');axes[1].set(xlabel='t [s]',ylabel='Acción');axes[1].legend()
    save(fig,'sensor_antiwindup.png')
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    for n in ('P','PI','PID'):
        ps=np.array(r['analisis_lineal'][nominal['id']+'/'+n]['polos_lazo_cerrado_z']);axes[0].scatter(ps[:,0],ps[:,1],marker='x',label=n)
    th=np.linspace(0,2*np.pi,200);axes[0].plot(np.cos(th),np.sin(th),'k:',lw=.7);axes[0].set(xlabel='Re(z)',ylabel='Im(z)',title='Sustituto LTI: polos discretos');axes[0].legend()
    rec=next(p for p in r['plantas'] if p['tipo']=='recuperacion' and p['D']==0)
    for n in ('OA_FF','P','PI','PID'):
        s=r['series'][rec['id']+'/uniformes/'+n];axes[1].plot(s['t'],s['w'],label=n)
    axes[1].plot(s['t'],s['r'],'k:',label='r');axes[1].set(xlabel='t [s]',ylabel='rad/s',title='Supuesto DC cero: regulación persistente falla');axes[1].legend(fontsize=7)
    save(fig,'polos_y_limite_dc.png')


def documentar(r,nominal):
    tabla='| Control | Kp | Ki | Kd | RMSE nominal | IAE | ISE | ITAE |\n|---|---:|---:|---:|---:|---:|---:|---:|\n'
    for n in ('OA_U0','OA_FF','P','PI','PID'):
        m=next(x for x in r['metricas'] if x['planta']==nominal['id'] and x['controlador']==n and x['marcas']=='uniformes')
        g=r['ganancias'].get(n,dict(kp=0,ki=0,kd=0))
        tabla+=f"| {n} | {g['kp']:.6f} | {g['ki']:.6f} | {g['kd']:.6f} | {m['rmse']:.4f} | {m['IAE']:.4f} | {m['ISE']:.4f} | {m['ITAE']:.4f} |\n"
    s=r['supuestos']
    texto=f'''# Diseño y simulación exploratoria P, PI y PID

**No se identificó una planta experimental suficiente. Todos los parámetros de
esta familia son hipótesis de simulación; ninguna ganancia autoriza uso físico.**

## Plantas, ecuaciones y transferencia

La pérdida de velocidad es z=ω0-ω. La planta física incremental tiene signo
negativo G=-H; con e=ω-r=(ω0-r)-z, u=C e, la transferencia de pérdida de velocidad
es HC/(1+HC), y ω sigue la referencia mediante la convención inversa del freno.
Para primer orden: H=K exp(-Ls)/(tau s+1), tau dz/dt+z=K u(t-L), polo -1/tau.
Para recuperación: H=[(D+A)tau s+D] exp(-Ls)/(tau s+1)^2. Se integra con
tau v'+v=u(t-L), tau h'+h=v, z=Dv+A(v-h), equivalente a
tau²z''+2tau z'+z=(D+A)tau u'(t-L)+D u(t-L).
Polos dobles -1/tau y cero -D/[(D+A)tau]. Para D=0 el cero en origen impide
una reducción estacionaria con entrada constante: una planta BIBO estable
no implica que PI pueda regular cualquier referencia con actuación acotada.

La nominal SUPUESTA es K=8 rad/s/u, tau=0.4 s, L=0.12 s, ω0={W0:.5f} rad/s.
K=8 expresa una caída hipotética de 2 rad/s a u=.25; tau=.4 permite explorar
varios periodos del sensor y L=.12 un retardo de un periodo aproximado.
Ninguno es una estimación experimental ni el resultado seleccionado de M5/M7.
Se exploran K=4/8/12, tau=.2/.4/.8, L=0/.12/.35 (27 combinaciones) y tres
plantas de recuperación (D,A,tau,L)=(4,12,.25,.12),(8,8,.4,.35),(0,16,.3,.12).
No se asigna probabilidad ni intervalo de confianza a esta familia. No cubre
toda incertidumbre física posible ni demuestra robustez garantizada.

## Controladores y ganancias

P: C=Kp; PI: C=Kp+Ki/s, polo en cero y cero -Ki/Kp.
PID filtrado: C=Kp+Ki/s+Kd s/(Tf s+1), polos 0 y -1/Tf;
ceros de (Kp Tf+Kd)s²+(Kp+Ki Tf)s+Ki. La derivada se aplica a la medición
en la implementación, evitando salto por referencia. Las transferencias r→ω
y perturbación→ω difieren bajo esta implementación de dos grados de libertad.

Se usa una regla tipo SIMC sobre la planta nominal hipotética, sin atribuirla
a una identificación: theta=L+Δ_sensor+5ms+Ts/2={s['theta']:.4f} s,
lambda=max(1s,4theta)={s['lambda_s']:.4f} s,
Kp=tau/[K(lambda+theta)], Ti=min(tau,4(lambda+theta)), Ki=Kp/Ti.
P usa ese Kp; PI añade Ki. PID agrega Td=tau/4=.1 s, Kd=Kp Td,
como comparación pedagógica, no como polo auxiliar identificado. Tf=.06 s
limita la amplificación derivativa; PID no se presupone superior.

{tabla}

Unidades reteniendo radianes como unidad de ingeniería y u adimensional:
Kp en s/rad, Ki en 1/rad y Kd en s²/rad. Ti, Td y Tf están en segundos.

## Muestreo, saturación y unilateralidad

Ts=20 ms, integración dt=1 ms, sensor óptico ocho marcas. Los eventos se
calculan por desplazamiento angular, se cuantizan a 1 ms y se entregan tras
5 ms; el controlador retiene la última velocidad entre marcas y no trata
ausencia/cotas como muestras. Se prueban marcas uniformes y pesos angulares
hipotéticos [1.10,.90,1.05,.95,1.12,.88,1.08,.92], suma=8. No son una calibración.
No se inventan mediciones experimentales: estas series son enteramente simuladas.

e_k=ω_med,k-r_k; df_k=alpha df_(k-1)+(1-alpha)(ω_med,k-ω_med,k-1)/Ts,
alpha=Tf/(Tf+Ts). I_cand=clip(I+Ki Ts e,0,u_max). Se acepta si la salida
sin saturar cae en [0,u_max], o si el signo del error ayuda a salir de saturación.
u=clip(Kp e+I+Kd df,0,u_max), con u_max=.25 EXPLORATORIO; no se modifica
el límite de firmware ni se extrapola el nuevo ensayo a U0.75.
Los JSON incluyen integral, acción, edad de muestra y curvas nominales/recuperación.
Se comparan dt=2/1/.5 ms para revisar sensibilidad numérica sin afirmar exactitud física.

La referencia hipotética reduce 1 rad/s entre t=1 y 3 s y vuelve a ω0 entre
t=12 y 14 s; dura 16 s. No es un protocolo físico autorizado de 16 s.
OA_U0 no frena; OA_FF aplica clip((ω0-r)/8,0,.25) con el mismo K nominal para
todas las plantas, sin conocimiento de la planta perturbada. P/PI/PID realimentan.
Si r>ω0 el freno no puede acelerar; el caso adicional r=ω0+.5 da acción cero
y error persistente. La saturación y el antiwindup no crean autoridad de actuación.
Se señalan cruces de los límites provisionales 30/120 RPM; no se continúa
interpretando esos escenarios como un ensayo realizable. No se modela la
planta de motor cortado para simular automáticamente una parada física.

## Estabilidad y métricas

Polos/ceros de planta, controlador y lazo discretos, máximos módulos y márgenes
se exportan para cada combinación. El análisis usa ZOH exacto de la planta y
retardo fraccionario, pero un sustituto de sensor uniforme a velocidad constante:
promedio por intervalo aporta Δ/2 y retención asíncrona otro Δ/2, más 5 ms.
Los márgenes continuos usan Padé de orden 3 del retardo equivalente. Son
análisis locales aproximados, no certificados del lazo híbrido no lineal.
El retardo exacto exp(-Ls) no tiene ceros/polos racionales finitos; Padé introduce
polos y ceros artificiales, y un sistema retardado puede tener infinitos modos.
La planta con DC cero conserva un modo interno marginal con PI/PID en el
sustituto: cancelar un cero de transferencia no legitima ignorar el estado integral.

RMSE, IAE, ISE e ITAE integran el error de velocidad verdadera simulada en
t>=1; ITAE usa tiempo desde t=1. IAE en rad, ISE en rad²/s e ITAE en rad·s.
Sobreimpulso de frenado mide exceso de caída respecto a 1 rad/s en la meseta
3<=t<12; asentamiento exige permanecer en ±0.02 rad/s hasta su final.
Si no se cumple o no aplica se guarda null; no se sustituye por cero.
Saturación superior/inferior y errores finales se exportan por escenario.
Las cajas de robustez son un barrido de hipótesis, no estadísticas experimentales.

## Decisión

El barrido permite comparar ventajas y limitaciones de P/PI/PID en estas
hipótesis. La realimentación puede corregir errores de ganancia estacionaria,
pero la periodicidad de las marcas puede empeorar la medición y la derivada.
Ningún resultado simulado valida el modelo ni habilita el PID físico.
Para diseño posterior conviene comenzar comparando P/PI con una familia
experimental defendible, medir retardo/contacto y resolver la incertidumbre DC.
No se recomienda trasladar directamente ninguna ganancia de este documento.
'''
    (OUT/'CONTROLADORES_EXPLORATORIOS.md').write_text(texto,encoding='utf-8')


if __name__=='__main__':ejecutar()
