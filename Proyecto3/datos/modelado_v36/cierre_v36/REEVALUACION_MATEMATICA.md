# Reevaluación matemática por cohortes V3.6

## Evidencia y separación

Los cuatro ensayos aprobados anteriores y su comparación se conservan en
`../comparacion_modelos/`. No se sobrescriben ni se mezclan con el ajuste
posterior a la corrección de sensibilidad. Sus velocidades iniciales y el
estado del sensor son diferentes. Se conserva la consigna como metadato;
no se sustituye por ella la velocidad medida.

TESTMOTOR `v36_sensor_corregido_u000_r1_20261202_215747.csv` tiene 89 filas, seis grupos válidos,
media de velocidades por revolución 78.497 RPM y
servo a 1200 us. PILOTO preposiciona a 1225 us. La diferencia de velocidad no
puede atribuirse exclusivamente a sensibilidad, reset o frenado residual:
el punto de servo y el protocolo cambian. No se usa TESTMOTOR como contrafactual U0.

R1 tiene 106 filas, 18 previos y 6 posteriores; R2 tiene 113 filas, 17 previos y
6 posteriores físicos (auditor original: 5). Se recupera el primer intervalo
posterior de R2, que no cruza ESCALON pero inicia antes de la primera fila ACTIVE.
Los dos intervalos cruzados se excluyen. Velocidades mínimas nominales
38.46/31.25 RPM y
últimas bajo frenado 51.72/63.56 RPM.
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

| Modelo | Tau s | L s | RMSE ID | RMSE selección | MAE selección |
|---|---:|---:|---:|---:|---:|
| M0 | 0 | 0 | 1.1916 | 1.4749 | 1.1231 |
| M1c | 1.4282e-05 | 0.37193 | 0.4809 | 1.6196 | 1.3793 |
| M2 | 0.75949 | 0 | 0.8539 | 1.4755 | 1.2053 |
| M3 | 0 | 0.37194 | 0.4809 | 1.6196 | 1.3793 |
| M4 | 0.1075 | 0.28626 | 0.5494 | 1.6580 | 1.4054 |
| M5 | 1.4282e-05 | 0.37193 | 0.4809 | 1.6196 | 1.3793 |
| M6 | 1.4282e-05 | 0.37193 | 0.4809 | 1.6196 | 1.3793 |
| M1 | 0.047106 | 0.65495 | 1.4736 | 1.9000 | 1.4654 |
| M7 | 0.2314 | 0.3298 | 0.2514 | 1.5010 | 1.3619 |
| M8 | 0.2314 | 0.3298 | 0.2514 | 1.5010 | 1.3619 |


En R1, M5 estima K=10.8516,
Tau=1.4282e-05 s y L=0.3719 s:
el rango de su jacobiano es 4/5,
por lo que la aparente dinámica rápida no queda identificada.
M7 estima A=37.6477, Tau=0.2314 s,
L=0.3298 s. M8 lleva D a
3.88e-10: agregar ganancia permanente no encuentra respaldo
en este ajuste, sin demostrar físicamente que D sea cero.
Al invertir las repeticiones, M7 estima Tau=
0.1584 s,
L=0.1869 s y predice R1
con RMSE=2.0789 rad/s.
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
& ..\build\venv\Scripts\python.exe scripts\python\comparar_modelos.py --cierre
& ..\build\venv\Scripts\python.exe scripts\python\simular_controladores_v36.py
```
