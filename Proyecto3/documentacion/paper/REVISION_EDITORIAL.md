# Revisión editorial y matemática final

Se conserva el contenido científico: no se ajustaron modelos, repitieron
ensayos ni cambiaron ganancias o resultados de simulación. El PDF definitivo
continúa en `Proyecto3_ASM_cierre.pdf`, con cuatro páginas IEEE, cuerpo de
10 puntos y etiquetas del diagrama de tamaño estándar de nota (8 puntos).

## Presentación de ingeniería

- Diagrama vectorial TikZ de referencia, error inverso, PI digital, saturación,
  anti-windup, servo, freno, rueda, motor DC, L298N, PWM y sensor de ocho marcas.
  Gris continuo identifica la cadena construida; azul discontinuo, el cierre
  exclusivamente simulado. El ESP32-S3 se desglosa por funciones.
- Se incorporan una vista general y un detalle de rueda/soporte, de las tres
  fotografías facilitadas por el usuario. Se copiaron sin retoques ni recortes;
  `fotografias/PROCEDENCIA.json` vincula nombres, dimensiones y SHA256. La foto
  lateral se conserva como fuente aunque no se reproduce en el paper.
- Resumen, encabezado y palabras clave en español. Tablas y referencias internas
  usan la misma denominación. Las cuatro referencias bibliográficas originales
  citadas permanecen resueltas; no se añadieron citas para aparentar evidencia.
- La depuración se resume y se remite a los informes técnicos. Se conserva la
  advertencia de que SENSORRESET no demuestra la causa única de los abortos.
- La tabla extensa de la cohorte anterior sigue en los resultados generados
  y los informes; el paper conserva sus hallazgos de no identificabilidad y
  error predictivo y prioriza la cohorte nueva, las figuras y el diseño.

## Comprobación matemática

Para la hipótesis nominal, `G_n(s)=-8 exp(-0.12s)/(0.4s+1)`, con entrada de
freno adimensional, `e=omega_medida-r` y `H_n=-G_n`. El PI usa las ganancias
originales sin reajuste: Kp=0.040160642570281124 s/rad y
Ki=0.10040160642570281 rad^-1. Su cero es -Ki/Kp=-2.5 rad/s.

Con medición ideal y sin saturación:

`T_n = -G_n C_PI/(1-G_n C_PI) = H_n C_PI/(1+H_n C_PI)`.

La cancelación nominal estable da `T_n=a exp(-Ls)/(s+a exp(-Ls))`,
a=8Ki=0.8032128514056225 s^-1 y aL=0.09638554216867469<pi/2. El criterio
corresponde exclusivamente a ese modelo ideal. No certifica sensor asíncrono,
incertidumbre, saturación ni la planta física. Con sensor lineal M, el
denominador es `1+H_n C_PI M`. Se compararon numéricamente la forma general
y la simplificada en una malla de frecuencias, usando ganancias sin redondear.

Para Ts=.020 s y la integral por Euler hacia atrás:

`C_PI(z) = Kp + Ki Ts z/(z-1)`

`= (0.04216867469879518 z - 0.040160642570281124)/(z-1)`.

El paper marca con aproximación los coeficientes decimales redondeados. PI se
justifica como candidato de menor complejidad, no como ganador general. Se
mantienen la comparación PID, su filtro y las limitaciones de autoridad unilateral.

RMSE usa media de cuadrados de errores discretos y unidades rad/s. IAE, ISE
e ITAE se integran por trapecios y tienen unidades rad, rad²/s y rad·s. ITAE
usa tiempo desde el inicio de evaluación. Se definen OA_U0 (sin freno) y OA_FF
(anticipación nominal sin realimentación).

Se corrigió además el origen explícito de los intervalos físicos restando
ESCALON y se distinguió la base B_j del extremo temporal b_i. Esto aclara
la notación existente y no cambia la extracción ni los resultados.

## Verificación y alcance

Se cotejaron 136 pruebas Python con JUnit y se volvieron a ejecutar con cero
fallos, errores o saltos; también los cuatro arneses C++ de escritorio. Los
300 casos constan en el JSON: cinco estrategias por 30 plantas y dos perfiles
de marcas. Los 20 artefactos reproducibles se cotejan con el registro del cierre
y su inventario; no se repitió la identificación ni el barrido de simulación
para esta revisión editorial. Se verificaron los SHA256 de los 116 CSV/TXT
originales. Son archivos preservados, no 116 ensayos independientes.

El registro `REVISION_EDITORIAL.json` contiene las comprobaciones y el SHA256
del nuevo PDF. El registro histórico `../ensayos/VERIFICACION_CIERRE_V36.json`
conserva el hash de la versión previa. El PDF nuevo fue compilado, renderizado
y revisado página por página. El log final no contiene referencias indefinidas,
caracteres faltantes ni desbordamientos. Persiste el aviso conocido del BBL
de Tectonic 0.15.0 y un underfull de distribución vertical, sin recortes visuales.

Desde `Proyecto3`:

```powershell
New-Item -ItemType Directory -Force ..\build\paper_editorial | Out-Null
& ..\build\tectonic\tectonic.exe --keep-logs --keep-intermediates --outdir ..\build\paper_editorial documentacion\paper\main.tex
& ..\build\venv\Scripts\python.exe scripts\python\verificar_paper_v36.py ..\build\paper_editorial\main.pdf --render ..\build\paper_editorial\render
```

No se modificó firmware, datos ni calibraciones, ni se abrió ningún puerto
físico. No se ejecutaron ensayos físicos ni operaciones Git de escritura/remotas.
