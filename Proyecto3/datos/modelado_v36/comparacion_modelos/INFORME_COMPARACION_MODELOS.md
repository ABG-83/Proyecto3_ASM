# Auditoría y comparación V3.6

Ningún candidato se considera validado. No hay ganancias físicas autorizadas.
Las capturas de validación ya se usaron antes y aquí intervienen en selección;
se necesita una confirmación nueva e independiente después de fijar metodología y modelo.

## Reproducción

Desde `D:\Progra\CentrosDeMesa\Proyecto3_ASM_entrega\Proyecto3` en PowerShell:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& ..\build\venv\Scripts\python.exe scripts\python\comparar_modelos.py
& ..\build\venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --basetemp=..\build\pytest_comparacion --junitxml=..\build\comparacion-tests.xml
```

Dependencias y versiones usadas: `{'python': '3.11.7', 'numpy': '2.4.6', 'scipy': '1.17.1', 'matplotlib': '3.11.2'}`. Sólo numpy, scipy,
matplotlib para comparar; pytest y control para regresiones existentes.
La salida se regenera únicamente en `comparacion_modelos`; nunca sobre los originales.
`manifest_originales.json` conserva tamaños y SHA256 de evidencia CSV/TXT/JSON,
incluidos históricos y abortados. Sólo las cuatro rutas de condiciones entran al ajuste/evaluación.
`auditoria_intervalos.json` enumera cada intervalo nuevo con su fila, pulso y decisión.

## Corrección metodológica separada

`preparar_fisico` no modifica lector, auditor, identificador ni validador originales.
Reconstruye fin=(t_us-edad_us)/1e6 e inicio=fin-periodo_us/1e6.
Usa ESCALON exacto, WARM y RELEASE de PILOTO_EVENT. El PWM sostenido debe ser 110,
PPR8, entradas coherentes y registro íntegro. Excluye cotas, inválidas, repetidos,
cruces del escalón y liberación. Sólo se usan dos segundos previos y frenado observado.
No se imputan datos ni se toman cotas como velocidad.

El filtro original actualiza `segmento` al timestamp de la fila ante cambios de
estado/u/PWM. El primer periodo completo posterior puede comenzar entre ESCALON
y esa primera fila: lo descarta pese a no cruzar ninguna orden. También rechaza un
periodo previo completo recibido por primera vez en una fila ACTIVE. Son dos
problemas distintos: frontera de segmento por fila y clasificación por estado de fila.
Las diferencias exactas son:

- `identificacion/v36_sosten_u025_20261202_200153.csv`: original {'antes': 19, 'despues': 7}; físico {'antes': 19, 'despues': 8}; recuperados [(56, 'despues')].
- `identificacion/v36_sosten_u050_r2_20261202_201425.csv`: original {'antes': 19, 'despues': 6}; físico {'antes': 19, 'despues': 7}; recuperados [(57, 'despues')].
- `validacion/v36_sosten_u025_r2_20261202_200522.csv`: original {'antes': 19, 'despues': 7}; físico {'antes': 19, 'despues': 8}; recuperados [(56, 'despues')].
- `validacion/v36_sosten_u050_r3_20261202_201703.csv`: original {'antes': 19, 'despues': 6}; físico {'antes': 20, 'despues': 6}; recuperados [(55, 'antes')].

Los conteos originales del auditor y del identificador coinciden en estas cuatro
capturas. Ambos comparten la exclusión indebida; no son evidencias independientes.
El nuevo método no recupera los intervalos que sí cruzan el escalón.
El evento ESCALON precede ACTIVE unos 0.2 ms: es una marca de orden al servo,
no de contacto o fuerza. La resolución efectiva del sensor tampoco es 1 us:
el muestreo del firmware es 1 ms, aunque los relojes se registren en microsegundos.
El reloj t_ms tiene cuantización y origen ligeramente diferente; no se mezcla con t_us.
Los errores máximos de reloj, redondeo de w, edad y cotejo TXT constan en la auditoría JSON.
RELEASE se registra después de ordenar motor=0 y servo libre; su timestamp no
acota con exactitud de microsegundos la orden anterior ni el movimiento mecánico.
Ningún periodo aceptado termina cerca de esa frontera en las cuatro capturas:
el último está al menos unos 70 ms antes. No se recupera un intervalo que cruce
la liberación usando la etiqueta de una fila posterior.

## Ecuaciones y protocolo

ω_i = b_j - d (a_i+b_i)/2 - A(u_j) F_i(Tau,L),
F_i = integral de [1-exp(-(t-L)/Tau)] H(t-L) en [a_i,b_i] dividida por (b_i-a_i).
Con Tau=0, F_i es la fracción del intervalo posterior a L. Unidades: ω,b,K en
rad/s (K por unidad adimensional u), d en rad/s², Tau,L en segundos.
El promedio de velocidad concuerda con Δθ/Δt sólo bajo marcas equiespaciadas.
No corresponde a una velocidad instantánea en el timestamp de la fila.

- M0: A=0; sólo bases y deriva compartida. Referencia sin efecto del freno.
- M1: G(s)=-K exp(-Ls)/(Tau s+1), ajuste y extracción originales.
- M1c: misma estructura, extracción física corregida; control de comparabilidad.
- M2: G(s)=-K/(Tau s+1), L=0; deriva común explícita.
- M3: G(s)=-K exp(-Ls). Aproximación observacional, no dinámica física completa.
- M4: M1c con Tau≥mediana de intervalos (0.103000 s).
  Es una hipótesis de resolución para sensibilidad; no demuestra Tau≥esa cota.
- M5: M1c exclusivamente U0.25. Una captura de ajuste y una de selección:
  no separa ley de ganancia, zona muerta, estado mecánico ni reproducibilidad.
- M6: A(u)=K_025 u o K_050 u, Tau,L,d comunes. Sólo dos ganancias locales;
  no se ajusta un polinomio ni se interpola/extrapola a niveles no medidos.

K≥0, d≥0, bases≥0; d también se estudia sin restricción y a cero en diagnóstico.
No hay una captura U0 sin freno después de t=0: d es una aproximación de tendencia
previa compartida, que puede absorber variación del motor/sensor, no fricción demostrada.
Las bases de identificación son parámetros libres; la selección usa sólo medias
previas corregidas por d, sin actualizar parámetros dinámicos con el tramo posterior.
OLS pesa cada observación igual. RMSE ponderado por tiempo se exporta como sensibilidad,
sin asumir una ley de varianza conocida. Multinicios y todos sus SSE se guardan.
Tau tiene límite numérico 100 veces la ventana post más corta; alcanzar ese
extremo significa dinámica lenta no resuelta, nunca estimación física confirmada.
L está entre 0 y la última observación común: retardos mayores no son observables.

## Resultados

| Modelo | K | Tau s | L s | RMSE ID post | MAE ID post | RMSE selección | MAE selección |
|---|---:|---:|---:|---:|---:|---:|---:|
| M0 | — | 0.00000 | 0.00000 | 0.9334 | 0.7409 | 1.4172 | 0.9765 |
| M1 | 4.6688 | 0.04711 | 0.65495 | 0.8179 | 0.6737 | 1.7087 | 1.1413 |
| M1c | 4.5016 | 0.05552 | 0.65353 | 0.7949 | 0.6571 | 1.6823 | 1.1227 |
| M2 | 384.3516 | 90.18290 | 0.00000 | 0.9026 | 0.6614 | 1.4319 | 0.9989 |
| M3 | 4.2571 | 0.00000 | 0.69623 | 0.7954 | 0.6593 | 1.6818 | 1.1313 |
| M4 | 5.1902 | 0.10300 | 0.64160 | 0.7947 | 0.6523 | 1.6938 | 1.1322 |
| M5 | 16.0343 | 0.42337 | 0.42804 | 0.4053 | 0.3468 | 0.5534 | 0.4668 |
| M6 | 8.6127/2.8589 | 0.03335 | 0.63999 | 0.6932 | 0.5176 | 1.6305 | 1.1463 |


La extracción corregida recupera tres periodos posteriores (uno en cada
captura salvo selección U0.50) y uno previo en selección U0.50. Quedan sólo
15 observaciones post de identificación y 14 de selección, repartidas en dos niveles.

M0 obtiene RMSE selección 1.4172 rad/s,
menor que M1c (1.6823) y M6
(1.6305). Esto NO demuestra ausencia de
efecto del freno: muestra que agregar esta forma dinámica no mejora la predicción
entre las repeticiones disponibles. En U0.50 M1c tiene RMSE
2.5118 y ACF1 por pulso
0.973; la estructura del error
es grande y persistente, no ruido blanco pequeño.

M1c estima Tau=0.05552 s, inferior a la mediana sensor
0.103 s. M3, con un parámetro menos, tiene SSE de
identificación 21.051060, frente a 21.043025 de M1c:
la mejora es de sólo 0.038%.
No se justifica identificar una dinámica rápida completa con esa diferencia.

Más aún, al reoptimizar K,L,d y bases, Tau=1e-05 s produce
SSE=21.051060 y Tau=90.1829 s produce
SSE=21.167061, sólo 0.589% sobre el mínimo.
En este último caso K=1817.38. Por tanto tampoco se excluye una
dinámica lenta con ganancia enorme por falta de régimen final. No es correcto
concluir únicamente que Tau es rápida: K,Tau y L son globalmente ambiguos.
M2 alcanza el techo numérico Tau≈90.18 s y
K≈384.35; a tiempos cortos sólo se observa una combinación
aproximada K/Tau, no esa ganancia estacionaria.

M4 termina en la cota Tau=0.103 s sin resolver la selección;
imponer resolución no crea información. La sensibilidad al retirar el último
periodo de cada captura lleva a K≈12970.4
y Tau≈24.16 s. Estos valores
extremos son diagnósticos de falta de información, no parámetros utilizables.

M6 estima K_025=8.613 y K_050=2.859,
equivalentes a caídas asintóticas 2.153 y
1.429 rad/s. La caída estimada menor para el nivel mayor
contradice una ley proporcional simple, pero no distingue no linealidad de
repetibilidad, historial o contacto. M5 reduce error de ajuste local pero su
RMSE selección U0.25 0.5534 no mejora
el de M3 en ese mismo nivel (0.4717).
No hay evidencia para preferir su mayor complejidad.


Estimaciones de fondo usando únicamente los dos segundos previos (diagnósticas,
no actualizan el ajuste ni prueban deriva física):

| Captura | Media previa rad/s | Base lineal t=0 rad/s | Deriva previa rad/s² | SD previa rad/s | CV fases |
|---|---:|---:|---:|---:|---:|
| v36_sosten_u025_20261202_200153 | 7.8741 | 7.9840 | -0.1093 | 0.4580 | 0.055 |
| v36_sosten_u050_r2_20261202_201425 | 8.0288 | 7.9246 | 0.1076 | 0.5939 | 0.066 |
| v36_sosten_u025_r2_20261202_200522 | 7.9299 | 8.0138 | -0.0857 | 0.4349 | 0.053 |
| v36_sosten_u050_r3_20261202_201703 | 8.0048 | 8.0036 | 0.0012 | 0.5223 | 0.058 |


M5 no compite directamente con el RMSE conjunto de ambos niveles. Las métricas
principales usan sólo intervalos post completos corregidos, también para M1;
su ajuste se mantiene original. MAE/RMSE/max/sesgo/R², duración, n y series por
ensayo están en CSV/JSON. R² agregado mezcla bases y niveles; no prueba capacidad
causal y puede ser negativo en ventanas cortas. Revisar también R² por ensayo.
No se estableció un umbral experimental de aceptación de error de control.

Referencia original reproducida con el código existente: RMSE ajuste completo
0.612807578880, RMSE selección original
1.776031799082 rad/s. Estos soportes difieren de
la tabla; ambos se conservan en `comparacion_modelos.json`.

## Identificabilidad, residuos y sensor

El jacobiano se calcula conjunto (dinámica, deriva, bases) y se normaliza por
columnas. Rango, singulares, condición y desviaciones locales están en parámetros.
Una condición finita sólo describe curvatura local, no evidencia física ni
unicidad global. M1 conserva además su condición libre original; el jacobiano
condicional de la reproducción con Tau,L fijos no es comparable al libre.
Las desviaciones iid son orientativas: errores correlacionados, pocas repeticiones,
restricciones activas y modelo imperfecto impiden IC fiables.

Los perfiles K,Tau,L reoptimizan el resto sólo con identificación; las curvas SSE
no son intervalos de confianza. La exploración de cota Tau, deriva firmada/cero,
ventana previa de 1 s y exclusión del último periodo post se guarda completa.
Esto permite detectar dependencia de pocos periodos finales y del límite impuesto.
No se escoge una cota porque reduzca el error en selección.

ACF1 por pulso y Durbin-Watson se exportan por ensayo; separación temporal irregular,
6–8 observaciones post y periodicidad de marcas impiden pruebas asintóticas fiables.
Las gráficas de residuos muestran estructura temporal; deben inspeccionarse junto
con la recuperación/no monotonicidad de U0.50, incompatible con asumir sin más
una respuesta monótona de primer orden más tendencia lineal.

El gráfico de fases usa periodos previos agrupados por contador módulo 8. Una
modulación repetida es compatible con separación angular desigual, excentricidad
o perturbación periódica; estos datos no permiten atribuirla exclusivamente a
geometría. El contador no es un índice angular absoluto entre capturas. No se
calibran ángulos usando el frenado ni se cambian las protecciones.
Grupos móviles de ocho periodos se muestran sólo como diagnóstico: su velocidad
media 2π/suma(periodos) requiere una vuelta y pierde resolución temporal; están
solapados y no son nuevas mediciones independientes. La corta ventana post no
contiene varias vueltas para resolver simultáneamente transitorio y periodicidad.

Los polos de primer orden son -1/Tau<0; M3 es BIBO estable para ganancia/retardo
finitos y M0 tiene transferencia nula del freno. Esta estabilidad de las
transferencias no garantiza estabilidad del lazo cerrado. La deriva es una
tendencia externa local ilimitada, no una planta estable global ni ley para extrapolar.

## Alcance y decisión

No hay evidencia suficiente para recomendar una función de transferencia como
planta de diseño físico. M1c es referencia metodológica, M3 una alternativa
parsimoniosa si la dinámica rápida queda sin resolver y M5 una hipótesis local
exploratoria. M6 permite explorar diferencias por nivel, pero una sola captura
por nivel en ajuste confunde no linealidad con repetibilidad/estado inicial.
El menor RMSE en selección no resuelve estas limitaciones.
El dominio observado es sólo PWM110, PPR8, freno sostenido ~1 s, U0.25/U0.50
y velocidades realmente registradas (la consigna 100 rpm no es la velocidad medida).
No cubre U0.75, otros PWM, parada completa ni rampas largas.

## Revisión de herramientas existentes

`leer_ensayo.py`: conversión de unidades y descarte de cota/invalidación correctos
para estas capturas; integridad detecta eventos de fallo, saltos de contador,
secuencia, reloj y pérdidas. La autoridad del CSV evita contaminación por eventos
externos del TXT. El nuevo extractor añade correspondencia de periodo y pulsos.
`identificar_modelo.py`/`validar_modelo.py`: comparten extracción y promedio
analítico; base libre en ajuste y anclaje previo en selección son protocolos
distintos explícitos. El defecto de segmentación no requiere modificar el firmware.
`auditar_captura.py`: usa misma frontera de fila defectuosa, conservada como referencia.
`disenar_controlador.py`: sólo simulación, P/PI y PID si hay segundo polo; usa
retardo efectivo con Ts/2 y medio periodo del sensor. La simulación idealiza marcas
uniformes, ignora deriva y no representa variación entre repeticiones. No se ejecutó
para derivar ganancias con esta planta no defendida.
`scripts/matlab/disenar_controlador.m`: usa planta supuesta si falta archivo MAT,
parámetros físicos de tarea, Ts uniforme y PWM apagado en la simulación mecánica;
no constituye validación V3.6 sostenida. No se ejecutó ni se modificó.
`ajustar_pulsos.py` y `comprobar_piloto.py` son análisis históricos de motor cortado,
no ajuste para estos cuatro ensayos sostenidos. `metricas.m` y `comparar_ensayos.m`
usan referencia de rampa/corte, no la predicción de la planta sostenida aquí comparada.

Las pruebas sintéticas son datos artificiales de software etiquetados como tales;
nunca se incorporan a los resultados experimentales.
