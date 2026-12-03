# Cierre local Proyecto3_ASM — V3.6

Fecha de análisis: 2026-12-02. Rama `fix/v36-seguridad-validacion`.

El software, análisis, simulación y paper quedan preparados para revisión local.
**No queda validada una planta experimental ni autorizado ningún controlador físico.**
Los pendientes son experimentales: no se simulan como si ya se hubieran resuelto.

## 1. Sensor: hallazgo, corrección y alcance causal

`start()` ya ordenaba motor=0 y posición de servo antes de `resetSensor()` y
SETTLE. La asignación `sensor=SensorData{}` reinicia count/rawEdges, last/period,
changed/sampled, rejected/gaps, shortRaw/minHigh/minLow/haveRawWidth,
raw/stable, hasPulse/hasPeriod/armed. GPIO y reloj se vuelven a tomar bajo
`sensorMux`; se recalcula minInterval según PPR y se limpian loggedPulse,
PeriodWindow, Stability, badWindows, windowRpm/windowAt/windowGood. La validez
de `measure()` se deriva de ese estado: necesita dos pulsos nuevos para velocidad.

Se demostró una carrera real: `sampleSensor()` tomaba `micros()` y GPIO antes
de entrar al bloqueo. Si un reset ocurría entre ambas operaciones, el timestamp
capturado era anterior a `sensor.sampled` y la resta unsigned creaba un hueco
espurio. El nuevo arnés de escritorio falla con el código previo en
`reset_callback_interleaving_no_false_gap` y pasa con reloj/GPIO dentro del
bloqueo. También verifica rollover, campos individuales, filtro alto/bajo,
dos pulsos nuevos y orden antes de energizar para todos los modos permitidos.

No se borran contadores durante WARM para hacer aceptable un ensayo. SETTLE
puede registrar movimiento real después del reset: un reinicio lógico no
demuestra inmovilidad física. No se añadieron periodos artificiales ni se
relajaron las protecciones. SENSORRESET manual exige IDLE y motor ordenado a
cero; el texto de respuesta ya no afirma desconexión física no comprobada.

Que la repetición posterior a SENSORRESET se completara no prueba causalidad
única: start ya reiniciaba el sensor, y también importan ajuste de sensibilidad,
ruido, fase óptica, movimiento residual y contacto. El firmware corregido sólo
se compiló; no fue cargado ni ensayado físicamente.

## 2. Capturador: recurrencia explicada

`v36_sensor_corregido_u025_r2_20261202_220539.txt` registra un ensayo con FIN
y después otro `ENVIADO PILOTO` e INICIO en la misma sesión. La regla de un
ensayo por archivo estaba actuando correctamente; el bucle permitía enviar
ese segundo arranque y su excepción terminaba marcando incompleto el primer CSV.

Ahora se bloquean órdenes de inicio duplicadas antes de escribirlas al puerto,
incluidas órdenes en cola sin haber recibido el primer INICIO. Un rechazo
explícito del firmware antes del ensayo permite corregir configuración y volver
a intentarlo. Un segundo INICIO recibido externamente después de FIN conserva
el primer CSV y el TXT bruto, cierra de forma controlada y envía S. Durante un
ensayo activo se sigue rechazando cualquier mezcla como fallo; la captura no
se declara completa. Los archivos originales afectados no se repararon ni borraron.

Para otra repetición: SALIR y un nuevo nombre CSV/TXT. No se abre automáticamente
otro archivo ni se inicia movimiento. `capturar_banco.py` hereda el capturador común.

## 3. Capturas y cohortes

Los cuatro ensayos aprobados y `comparacion_modelos/` anteriores se conservan
como referencia. No se mezclan con las capturas tras el ajuste de sensibilidad.
Los CSV/TXT nuevos permanecen en `datos/validacion_seguridad/`; su inclusión se
hace por referencias explícitas, no por copiar o recorrer indiscriminadamente
todos los CSV para ajustar. El manifest del cierre contiene 116 archivos originales
CSV/TXT con SHA256 y se comprueba que no cambian.

| Captura nueva | Filas | Previos físicos | Posteriores auditor | Posteriores físicos | Uso |
|---|---:|---:|---:|---:|---|
| TESTMOTOR U0 `215747` | 89 | — | — | — | Diagnóstico; seis grupos válidos, media 78.4967 RPM |
| PILOTO U0.25 R1 `220357` | 106 | 18 | 6 | 6 | Identificación |
| PILOTO U0.25 R2 `220819` | 113 | 17 | 5 | 6 | Selección |

En R2 se recupera `[0.029840,0.142840]` s relativo a ESCALON. Es completo:
comienza después de la orden, aunque antes del timestamp de la primera fila
ACTIVE. Cada ensayo mantiene excluido un intervalo cruzado. Se conservaron
cotas como tales, sin tratarlas como velocidades medidas nuevas.

Los eventos iniciales son 69.04/69.12 RPM; las mínimas nominales 38.46/31.25 RPM
y las últimas bajo frenado 51.72/63.56 RPM. R1 presenta cero transiciones cortas
en los grupos WARM; R2 seis en WARM y ocho en la consulta posterior final.
Son transiciones digitales cortas, distintas de pulsos aceptados. Ambas capturas
cumplen las comprobaciones actuales de huecos, descartes, filas y pérdidas;
esto no certifica una medición angular exacta.

TESTMOTOR usa servo 1200 us y PILOTO 1225 us: no se utiliza como un U0
equivalente para restar deriva ni explicar toda la diferencia de velocidad.
Se conservan las capturas incompletas `220231`, `220539` y el aborto `220648`
por LIMITE_RPM_SUPERADO (~133.93 RPM). El inventario JSON registra cada decisión.

## 4. Reevaluación matemática

Resultados completos: `datos/modelado_v36/cierre_v36/reevaluacion_modelos.json`,
`resumen_modelos_nuevos.csv` y `REEVALUACION_MATEMATICA.md`. La comparación
anterior conserva los resultados de ambos niveles previos. Las siguientes
métricas son sólo posteriores completos, en rad/s, para la nueva cohorte.

| Modelo | RMSE R1 | RMSE selección R2 | MAE R2 |
|---|---:|---:|---:|
| M0 fondo | 1.1916 | 1.4749 | 1.1231 |
| M1 anterior transferido | 1.4736 | 1.9000 | 1.4654 |
| M1c/M5 local | 0.4809 | 1.6196 | 1.3793 |
| M2 sin retardo | 0.8539 | 1.4755 | 1.2053 |
| M3 ganancia retardada | 0.4809 | 1.6196 | 1.3793 |
| M4 restricción de resolución | 0.5494 | 1.6580 | 1.4054 |
| M6 un solo nivel | 0.4809 | 1.6196 | 1.3793 |
| M7 recuperación/DC cero impuesto | 0.2514 | 1.5010 | 1.3619 |
| M8 recuperación/DC libre no negativo | 0.2514 | 1.5010 | 1.3619 |

Las cifras redondeadas de esta tabla son una lectura del CSV reproducible,
que conserva toda la precisión. M1c/M5/M6 colapsan a la misma estructura con
un solo nivel; no se identifica no linealidad con U en la cohorte nueva.

M5: K=10.8516, Tau≈0.0000143 s, L=0.37193 s, deriva≈0; las bases se exportan en JSON;
su jacobiano tiene rango 4/5 y Tau no es identificable. M7:
`G=-A Tau s exp(-Ls)/(Tau s+1)^2`, con A=37.6477, Tau=0.231397 s,
L=0.329797 s y deriva≈0. M8 agrega D con `G=-[(D+A)Tau s+D]exp(-Ls)/(Tau s+1)^2`
y el ajuste lleva D≈3.9e-10. Ese límite no demuestra DC físicamente nula.
Al invertir las repeticiones, M7 da A=49.6211, Tau=0.158357 s, L=0.186902 s
y RMSE predictivo sobre R1=2.0789 rad/s. Se pierde capacidad predictiva pese
a describir bien cada curva por separado. M0 tampoco demuestra ausencia de
frenado; sus métricas refutan usar RMSE mínimo como único criterio de validación.

Se integran predicciones por intervalo y se conservan residuos, ACF1 por pulso,
sesgo, máximos, R², métricas ponderadas por tiempo, perfiles de Tau y diagnóstico
del jacobiano. Seis periodos post por ensayo, modulación periódica y dos
repeticiones no permiten IC estadísticos fiables. No se añaden ángulos libres
ni polos adicionales para mejorar artificialmente el ajuste.

El perfil módulo 8 previo tiene similitud entre repeticiones tras desplazar
el índice (máxima correlación descriptiva 0.9679). Sin índice absoluto ni
referencia independiente no se distinguen geometría, excentricidad, dinámica
intra-vuelta y ruido. No se cambió calibración usando esa correlación.

## 5. Control exploratorio: ganancias y resultados

No se identificó una planta suficiente. La simulación usa una nominal SUPUESTA
K=8 rad/s/u, Tau=.4 s, L=.12 s, más 29 alternativas hipotéticas. Incluye dos
distribuciones ópticas, 20 ms de control, temporización óptica de 1 ms y entrega
5 ms después, retención entre pulsos, saturación unilateral `[0,.25]` y
antiwindup condicional. La duración simulada 16 s no es un ensayo físico permitido.

Con error `e=omega-r`, Kp en s/rad, Ki en 1/rad y Kd en s²/rad:

| Controlador exploratorio | Kp | Ki | Kd |
|---|---:|---:|---:|
| P | 0.04016064 | 0 | 0 |
| PI | 0.04016064 | 0.10040161 | 0 |
| PID filtrado | 0.04016064 | 0.10040161 | 0.00401606 |

Ti=.4 s, Td=.1 s y Tf=.06 s. Las ganancias derivan de una regla tipo SIMC
sobre la nominal hipotética, lambda=1 s y theta=.245 s; la derivada de PID
es una elección comparativa explícita, no un segundo polo medido.

| Estrategia, nominal uniforme | RMSE | IAE | ISE | ITAE |
|---|---:|---:|---:|---:|
| OA sin freno | .8300 | 11.0000 | 10.3333 | 71.5000 |
| OA anticipación nominal | .1224 | 1.0593 | .2247 | 7.3195 |
| P | .6301 | 8.3617 | 5.9559 | 53.6261 |
| PI | .2187 | 2.1750 | .7173 | 15.8372 |
| PID | .2216 | 2.1861 | .7369 | 15.9397 |

Son errores de velocidad verdadera simulada, no experimentales. La referencia
cae 1 rad/s en dos segundos. OA anticipada resulta favorable en la nominal
porque conoce su ganancia; usa esa misma ganancia cuando la planta cambia.
Los mayores módulos de polo del sustituto discreto nominal son P=.88744,
PI=.97997 y PID=.97703. El análisis local con sensor equivalente no certifica
el lazo asíncrono y saturado.

PI/PID asientan en 3.032/2.953 s desde fin de rampa, con sobreimpulso de
frenado .243/.262%. En 60 casos por controlador, peores RMSE P=.8246,
PI=.7616 y PID=.7701; asientan en 0/28/29 casos. No existe superioridad general
del PID ni robustez demostrada fuera de este barrido. Una planta DC cero conserva
un modo integral interno marginal y no puede sostener una reducción estacionaria
con entrada acotada. Una consigna mayor que la velocidad libre tampoco es
alcanzable con freno unilateral.

`CONTROLADORES_EXPLORATORIOS.md` contiene transferencias, ecuaciones, unidades,
saturación, adquisición y definiciones de métricas; el JSON incluye polos/ceros,
márgenes aproximados con Padé, curvas, estados y convergencia con dt=2/1/.5 ms.
No se generaron comandos de ganancias para actuadores.

## 6. Paper y artefactos

`documentacion/paper/Proyecto3_ASM_cierre.pdf`: cuatro páginas IEEE con fuentes
LaTeX completas, tres tablas regeneradas y dos figuras que separan datos reales
y simulación. Se sustituyeron secciones provisionales y se corrigió el texto
que confundía motor cortado histórico con frenado sostenido actual.
Los resultados históricos siguen disponibles en sus informes originales.

Archivos de software modificados: `firmware/BancoFrenado/Banco.h`,
`scripts/python/capturar.py`, `scripts/python/comparar_modelos.py` y el stub
`tests/stubs/Arduino.h`. Nuevos: `analisis_cierre_v36.py`,
`simular_controladores_v36.py`, `generar_paper_v36.py`, `verificar_paper_v36.py`,
`scripts/Verificar-CierreV36.ps1`, `tests/test_cierre_v36.py`,
`tests/test_paper_v36.py`, `tests/verificar_reset_sensor.cpp`,
`requirements_cierre_v36.txt`, informes y artefactos de cierre.

## 7. Verificación y reproducción

Comando integral desde `Proyecto3` (no carga, monitor, serie ni pruebas físicas):

```powershell
& .\scripts\Verificar-CierreV36.ps1
```

El script usa herramientas locales ya instaladas en `../build`: Python con
numpy/scipy/control/matplotlib/pytest/PyMuPDF, ziglang y Tectonic 0.15.0.
PlatformIO usa ESP32-S3, plataforma 7.1.3, Arduino 2.0.17. La primera instalación
de LaTeX descargó la herramienta/bundle; el análisis numérico no consulta servicios.
Las cachés permiten compilar después sin reacondicionar los datos.
Las versiones Python usadas están fijadas en `scripts/python/requirements_cierre_v36.txt`.
Los comandos individuales son:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
& ..\build\venv\Scripts\python.exe scripts\python\comparar_modelos.py --cierre
& ..\build\venv\Scripts\python.exe scripts\python\simular_controladores_v36.py
& ..\build\venv\Scripts\python.exe scripts\python\generar_paper_v36.py
& ..\build\venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --basetemp=..\build\pytest_cierre --junitxml=..\build\cierre-tests.xml
platformio run --project-dir tests/esp32s3
& ..\build\tectonic\tectonic.exe --keep-logs --keep-intermediates --outdir ..\build\paper_cierre documentacion\paper\main.tex
& ..\build\venv\Scripts\python.exe scripts\python\verificar_paper_v36.py ..\build\paper_cierre\main.pdf --render ..\build\paper_cierre\render
```

El script integral además compila y ejecuta los cuatro arneses C++. El reporte
de verificación final se genera en `build/cierre_verificacion.json` en la raíz
del repositorio. Se inspecciona visualmente cada página renderizada.
Tectonic 0.15.0 en Windows emite un aviso de consistencia al revisar cambios
del BBL y llega al límite de seis pasadas; el PDF final sí contiene las cuatro
referencias y cruces resueltos. No se usa una pasada sólo TeX que podría dejar
un PDF antiguo mientras escribe únicamente XDV. Se elimina sólo el PDF temporal
de compilación antes del build y se exige uno nuevo. Dos avisos underfull de
justificación no producen texto cortado; la inspección visual verifica el resultado.

Resultado final: **136 pruebas Python aprobadas**, cero errores/fallos/saltos;
cuatro arneses C++ aprobados (incluidos los 14 escenarios del logger), firmware
ESP32-S3 compilado (19704 bytes RAM, 324561 bytes flash) sin carga; **20 artefactos
numéricos/gráficos con SHA256 idénticos entre dos ejecuciones**; 116 originales
intactos. El PDF final de cuatro páginas se inspeccionó visualmente, con columnas
finales balanceadas, tablas, figuras, referencias resueltas y sin texto cortado.
La evidencia archivada está en `VERIFICACION_CIERRE_V36.json` junto a este informe.

| Requirement | Evidence |
|---|---|
| Reinicio completo y carrera | `verificar_reset_sensor.cpp`: `reset_callback_interleaving_no_false_gap`, `reset_callback_rollover`, `first_pulse_after_reset_has_no_period`, `second_pulse_new_period_only`, `start_never_energizes_before_reset` |
| Un ensayo por archivo, sin enviar otro arranque | `test_receiver_blocks_queued_duplicate_start_before_serial_write`; `test_receiver_extra_start_closes_cleanly_and_sends_stop` |
| Nuevos intervalos y separación de cohortes | `test_new_capture_counts_and_short_transition_evidence`; `test_delivered_cohorts_and_hypothetical_simulation_are_separate` |
| Recuperación y predicción sin reajuste | `test_recovery_interval_average_against_independent_quadrature`; `test_recovery_identification_and_prediction_isolation` |
| Unilateralidad, antiwindup y adquisición asíncrona | `test_unilateral_control_and_antiwindup_release`; `test_asynchronous_sensor_does_not_update_every_control_tick`; `test_unreachable_higher_speed_remains_unreachable` |
| Modelo, métricas y estabilidad simulada | `test_simulated_fopdt_step_matches_analytic_solution`; `test_control_metrics_have_analytic_integrals_and_no_false_settling`; `test_closed_loop_nominal_stability_and_zero_dc_internal_limit` |
| PDF íntegro y renderizado | `test_paper_verification_requires_actual_citations_and_parameters`; `test_paper_verification_renders_without_changing_pdf`; revisión visual de cuatro páginas finales |

## 8. Pendientes reales

No quedan tareas de software o documentación requeridas sin intentar. La validez
de planta y controlador físico queda pendiente de evidencia, no de activar una bandera:

1. Referencia angular/velocidad independiente y marcas indexadas para diagnosticar
   geometría y sensibilidad sin calibrar a partir del propio transitorio.
2. Ensayos U0 con servo 1225 us y protocolo equivalente a PILOTO; más repeticiones
   alternadas, documentando contacto, temperatura y velocidad inicial.
3. Varias vueltas post-transitorio dentro de límites seguros y medición de
   orden frente a contacto real para separar retardo y cambio de carga.
4. Criterios de aceptación fijados antes de reservar nuevas capturas confirmatorias.
5. Nueva revisión y autorización antes de cualquier firmware cargado o prueba física.

No se abrió COM3 ni otro puerto físico, no se cambió calibración, no se debilitó
ninguna protección y `PID_PHYSICAL_ENABLED` permanece `false`. No se hizo push,
merge, release ni tag. Se conserva el cambio previo de `../README.md` sin tocarlo.
