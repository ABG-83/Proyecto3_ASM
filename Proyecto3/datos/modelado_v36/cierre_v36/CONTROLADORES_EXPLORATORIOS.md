# Diseño y simulación exploratoria P, PI y PID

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

La nominal SUPUESTA es K=8 rad/s/u, tau=0.4 s, L=0.12 s, ω0=7.22985 rad/s.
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
a una identificación: theta=L+Δ_sensor+5ms+Ts/2=0.2450 s,
lambda=max(1s,4theta)=1.0000 s,
Kp=tau/[K(lambda+theta)], Ti=min(tau,4(lambda+theta)), Ki=Kp/Ti.
P usa ese Kp; PI añade Ki. PID agrega Td=tau/4=.1 s, Kd=Kp Td,
como comparación pedagógica, no como polo auxiliar identificado. Tf=.06 s
limita la amplificación derivativa; PID no se presupone superior.

| Control | Kp | Ki | Kd | RMSE nominal | IAE | ISE | ITAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| OA_U0 | 0.000000 | 0.000000 | 0.000000 | 0.8300 | 11.0000 | 10.3333 | 71.5000 |
| OA_FF | 0.000000 | 0.000000 | 0.000000 | 0.1224 | 1.0593 | 0.2247 | 7.3195 |
| P | 0.040161 | 0.000000 | 0.000000 | 0.6301 | 8.3617 | 5.9559 | 53.6261 |
| PI | 0.040161 | 0.100402 | 0.000000 | 0.2187 | 2.1750 | 0.7173 | 15.8372 |
| PID | 0.040161 | 0.100402 | 0.004016 | 0.2216 | 2.1861 | 0.7369 | 15.9397 |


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
