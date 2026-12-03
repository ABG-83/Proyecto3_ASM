# Informe V3.6 — candidato de seguridad, adquisición y validación

Fecha de verificación: 2026-12-02. Repositorio ABG-83/Proyecto3_ASM.
Rama de trabajo `fix/v36-seguridad-validacion`, creada previamente y recibida
limpia en `1a0790d`. Base revisada: `origin/fix/pwm` en
`1a0790dbeffeab271d36e2265bd3c266f502e454`. Comparación con `origin/main`
V3.5 en `2ba37009079c1b3125d105901082204d607a5931`. Se usaron las referencias
locales disponibles; no se publicó ni fusionó el trabajo.

## Auditoría y correcciones

La diferencia V3.5 → fix/pwm introduce SOSTEN1, referencia de rampa y control
periódico con velocidad retenida; además añade soporte al CSV real de 23 columnas
en lectura/identificación/diseño. Se conservó ese enfoque. Hallazgos:

| Hallazgo | Corrección o tratamiento |
| --- | --- |
| Fin de ACTIVE ordenaba freno libre y cortaba el motor un ciclo después | Usa normalStop: PWM0 antes de liberar. También revisadas S/R/X/!, fallos y RELEASE |
| Error de servo podía dejar motor activo con ready=false | Corte del motor en la ruta de error, antes de apagar la señal del servo |
| Protecciones brutas de KICK/WARM no cubrían OA/PID sostenido por igual | Guardia común de pérdida de pulsos, medición inválida, huecos, descartes y sobrevelocidad; ACTIVE también vigila baja velocidad y saltos de pulsos |
| OA dependía de hasPulse para detectar ausencia, aun cuando un hueco lo borra | Ausencia desde la energización aunque hasPulse sea falso; huecos también abortan |
| Plazo fijo 800 ms sin relacionarlo con marcas | Plazo 3×periodo limitado a 300..800 ms; con 30 rpm/PPR8 son 750 ms; vigilancia de arranque sin pulsos a 800 ms |
| Bloqueo contra el freno descrito como saturación normal | Baja velocidad o falta de pulsos son fallo; máximo sostenido 3 s y ensayo global 15 s. No se afirma protección de corriente |
| Medición inicial PID tomada de promedio y fechada como nueva | Se retiene último periodo bruto con su edad real; el primer periodo que cruza ACTIVE se excluye de las actualizaciones |
| CSV no representaba la velocidad realmente usada en cada ciclo PID | PID_CICLO por ciclo con w_usada, error, referencia, u, indicador nuevo y contadores distintos |
| PID aceptaba dt NaN | Rechaza tiempos y parámetros no finitos, además de mediciones no finitas; conserva saturación e integral condicional |
| Pérdidas USB silenciosas y mensajes truncados | Contadores y aviso USB; truncación contabilizada; FILA seq=N y total FIN sin cambiar el esquema de 23 columnas |
| Capturador común perdía filas sin encabezado; capturador antiguo cortaba fragmentos en timeout | Capturador único con ensamblado y recuperación tipada de encabezado; conserva cola parcial y marca captura incompleta |
| Lector descartaba información de fallos antes de identificar | Conserva contadores, indicadores y eventos; aceptación estricta separada de lectura histórica |
| Se podían usar periodos cruzando cambios de estado/entrada | Se excluyen para el ajuste y el PID; se cuentan completos antes y después del escalón |
| Validación no comparaba PWM con el modelo | Exige PWM coincidente; ajuste rechaza mezcla de condiciones. Condiciones PPR8/Ts20 verificadas en manifiesto/diseño |
| Rango del Jacobiano era el único control numérico | Normalización por columnas, rango y condición <=1e6; conserva convergencia con varias inicializaciones |
| Planta predeterminada o modelo no validado producían comandos de ganancias | Sin planta de reemplazo, sin comandos de actuadores desde diseño; modelos/informes quedan provisionales y PID físico bloqueado |
| Documentación proponía casi detener rueda y copiar ganancias de ejemplo | Procedimiento sustituido: bloqueo es fallo, preparación PWM110 no prueba frenado seguro, sin ganancias definitivas |

Se redujo el ámbito físico permitido del modo sostenido a MPWM110/KICK110,
LIBRE0/PPR8 y U<=0.75. SOSTEN0 sigue siendo el arranque predeterminado.
Los límites heredados de otros modos no se aumentaron. No se instalaron
ganancias finales. `BancoFrenado.ino` permanece como entrada oficial.

## Archivos modificados y añadidos

Rutas relativas a la raíz del repositorio:

| Archivos | Propósito |
| --- | --- |
| `Proyecto3/firmware/BancoFrenado/Banco.h` | Seguridad, estados, PID sostenido, límites y registro |
| `Proyecto3/firmware/BancoFrenado/ControlCore.h` | Guardia comprobable sin hardware, plazo de pulsos y entradas PID |
| `Proyecto3/scripts/python/capturar.py`, `capturar_banco.py` | Captura única CSV/TXT, encabezados, fragmentos y señales de integridad |
| `Proyecto3/scripts/python/leer_ensayo.py` | Compatibilidad histórica, reconocimiento tipado y validación estricta |
| `Proyecto3/scripts/python/identificar_modelo.py` | Intervalos completos, fallos, condiciones y ajuste condicionado |
| `Proyecto3/scripts/python/validar_modelo.py` | Condición PWM coincidente y resultado sin autorización automática |
| `Proyecto3/scripts/python/disenar_controlador.py` | Candidatos de simulación, sin modelo supuesto ni órdenes físicas |
| `Proyecto3/scripts/python/auditar_captura.py` (nuevo) | Informe de integridad y cantidad de intervalos; salida no cero si no es apta |
| `Proyecto3/tests/test_v36.py`, `verificar_seguridad.cpp` (nuevos) | Casos Python y arnés de firmware real con periféricos simulados |
| `Proyecto3/tests/stubs/Arduino.h`, `Preferences.h`, `esp_timer.h`, `driver/ledc.h` (nuevos) | Sustitutos de periféricos exclusivamente para el arnés de escritorio |
| `Proyecto3/tests/esp32s3/platformio.ini`, `Proyecto3/tests/README.md` (nuevos) | Configuración y comandos de verificación reproducibles |
| `README.md`, `Proyecto3/README.md`, `Proyecto3/datos/README.md` | Estado y uso actual sin confundirlo con Tarea2 o registros históricos |
| `Proyecto3/documentacion/ensayos/Procedimiento_V36.md`, `PID.md` | Protocolo actual y aviso de instrucciones históricas sustituidas |
| `Proyecto3/documentacion/ensayos/Informe_V36.md` (nuevo) | Este informe |

No se cambió ningún CSV/TXT histórico ni el manifiesto de ensayos. No se
sobrescribió trabajo local previo. Los entornos, binarios, cachés y XML de
ejecución quedan bajo `build/`, ya ignorado. No se añadió una exclusión Git
para ocultar archivos de trabajo. No se modificaron tags, main ni develop.

## Pruebas y evidencia

Python 3.11.7: pytest 9.2.0, numpy 2.4.6, scipy 1.17.1, control 0.10.2,
matplotlib 3.11.2. Se instalaron en un entorno aislado bajo build/venv.
Autopruebas de escritorio: Zig 0.17.1 como compilador C++17. La salida de
pytest fue **29 passed**, salida 0; XML en `build/python-tests.xml`.

Comando Python ejecutado desde la raíz:

```text
build/venv/Scripts/python.exe -m pytest Proyecto3/tests/test_v36.py -q -p no:cacheprovider --basetemp=build/pytest --junitxml=build/python-tests.xml
```

Se compilaron y ejecutaron `verificar_nucleo.cpp` (PASS: ControlCore selftest)
y `verificar_seguridad.cpp` (PASS, sin advertencias en la ejecución final con
Wall/Wextra). El segundo incluye Banco.h real y sustituye solamente periféricos.

| Requirement | Evidence |
| --- | --- |
| Corte antes de liberar y fin normal | C++ `motor_before_release`, `normal_finish`, razón TIEMPO_FRENO |
| S/R/X/! y emergencia dentro de una orden parcial | C++ `stop_commands`, `emergency_motor_first`, `immediate_emergency_partial_command` |
| Fallos de PWM/periféricos | C++ `servo_failure_cuts_motor`, `motor_pwm_failure`, `motor_pwm_failure_latches` |
| Pérdida del sensor incluso con hasPulse=false | C++ `sensor_loss_without_hasPulse`, razón SIN_PULSOS_CON_MOTOR, en OA y PID |
| Sobrevelocidad, baja velocidad/posible bloqueo | C++ `overspeed`, `low_speed_blockage`, con motivos concretos en OA y PID |
| Huecos, descartes, periodos inválidos y pulsos sin procesar | C++ `sensor_gap`, `rejected_pulse`, `invalid_period`, `unprocessed_pulses`, en ambos modos |
| Plazos de marcas, límites temporales y rollover | C++ `timeout_spacing`, `timeout_before`, `timeout_at`, `startup_before_timeout`, `startup_at_timeout`, `sensor_age_rollover`, `held_time_ceiling`, `global_time_limit`, `control_lateness` |
| SOSTEN0 y restricción al PWM comprobado | C++ `sosten0_default`, `hold_start_pwm110`, `unverified_pwm_locked` |
| Retención, periodos cruzando estados y conteo de actualizaciones | C++ `pid_hold_between_marks`, `cross_state_interval_excluded`, `complete_interval_update` |
| Velocidad/error/referencia/acción usados registrados | C++ `pid_used_speed_logged`; formato PID_CICLO por ciclo en Banco.h |
| Saturación, anti-windup, derivada y datos inválidos | C++ `pid_saturation`, `pid_antiwindup`, `pid_invalid_dt`, `pid_invalid_measurement`; selftest `no_reference_derivative_kick` y `held_saturation` |
| PID físico sin autorización experimental | C++ `unvalidated_pid_locked` |
| Encabezado perdido inequívoco | `test_header_recovery_reader_and_capture`, `test_ambiguous_header_and_invalid_rows_rejected` |
| Captura parcial, filas corruptas, fragmentos y preservación de TXT | `test_partial_row_and_duplicate_header_rejected`, `test_capture_reassembles_fragments_preserves_tail_and_only_sends_stop` |
| Pérdidas de registro y USB | `test_record_sequence_detects_silent_loss`, `test_fault_events_invalidate_identification`, C++ `log_truncation_counted` |
| Eventos inicio/escalón/fin e integridad temporal/sensor | `test_missing_start_finish_and_step_are_rejected`, `test_sensor_and_queue_counters_invalidate_identification`, `test_missing_pulse_and_time_hole_are_rejected`, `test_time_hole_is_rejected` |
| Intervalos completos y cotas excluidas | `test_complete_intervals_and_no_speed_bounds`, `test_capture_audit_counts_intervals` |
| Formato de ocho columnas e históricos | `test_legacy_eight_column_reading`, `test_historical_regression_oa_and_coast` |
| Ajuste identificable y caso degenerado | `test_fit_recovers_known_synthetic_parameters`, `test_unidentifiable_fit_rejected` |
| Condiciones separadas por PWM y validación independiente | `test_identification_separates_pwm_and_keeps_model_provisional`, `test_validation_pwm_must_match`, `test_validation_keeps_parameters_and_does_not_authorize` |
| Modelo predeterminado/no validado sin instrucciones autorizadas | `test_missing_or_unpowered_model_cannot_design`, `test_unvalidated_design_never_prints_actuator_commands` |

La revisión de aserciones comprobó valores concretos, excepciones, límites,
orden de acciones, estados y motivos de parada; se reforzaron los motivos para
que otro corte accidental no hiciera pasar los casos de sensor. No se realizó
medición de cobertura ni ejecución de mutaciones; no se afirma cobertura total.

## Regresión histórica

Se comparó el lector de origin/fix/pwm con el nuevo sobre los ocho CSV de
capturas existentes, sin incluir manifiestos o resúmenes. Informe de ejecución
local: `build/regresion_historica.json`.

| Captura | Antes | Ahora | Uso para identificación sostenida |
| --- | --- | --- | --- |
| OA_U025, OA_U050, OA_U075 | 95 filas cada una | 95 filas cada una | 0 intervalos completos antes con PWM0 y 0 después; 1 cruzado excluido en cada una |
| PILOTO_V32 | 119 filas | 119 filas | 0 completos antes/después bajo esa condición; 1 cruzado excluido |
| COAST | Rechazo por modo | 139 filas | Sin escalón de freno; no equivale a identificación sostenida |
| TESTMOTOR | Rechazo por modo | 89 filas | Sin escalón de freno; no equivale a identificación sostenida |
| v35_ajuste_p_01 | Rechazo en línea 90 | Mismo rechazo | Mezcla de modo o reinicio de tiempo |
| v35_ajuste_pid_01 | Rechazo en línea 92 | Mismo rechazo | Mezcla de modo o reinicio de tiempo |

Algunas capturas antiguas también carecen del evento INICIO requerido por la
aceptación actual. Se pueden leer para estudio histórico, pero no se completan
ni se promueven artificialmente a datos válidos de identificación.

## Compilación y límites de la verificación

Se compiló BancoFrenado.ino para ESP32-S3, USB_MODE=1 y USB_CDC_ON_BOOT=1,
con PlatformIO Espressif32 7.1.3, framework instalado
`4.20017.260907+sha.dcc1105b` (Arduino 2.0.17), toolchain Xtensa GCC 8.4.0.
La configuración local `build/esp32/platformio.ini` usa las mismas fuentes,
placa y flags que la configuración reproducible en `tests/esp32s3`.
Resultado: SUCCESS. RAM estática 19 712/327 680 bytes; flash
324 281/3 342 336 bytes. La cola del logger ocupa además memoria dinámica.
Se generaron ELF/BIN bajo build; no se ejecutó upload ni monitor.

La compilación de Arduino IDE con core 3.x no se ejecutó. Confirmar la placa,
memoria y versión exactas que se vayan a usar antes de una carga manual.
Los periféricos simulados prueban decisiones y orden de llamadas, no la
respuesta eléctrica ni mecánica. No se verificaron corriente, temperatura,
tiempo real sobre el ESP32 conectado ni entrega USB con el banco físico.
No hay capturas nuevas, planta sostenida identificada ni ganancias autorizadas.

## Condiciones pendientes de la primera prueba física

1. Responsable del banco verifica limitación física de corriente, condiciones
   eléctricas/térmicas y corte físico accesible. No hay evidencia suficiente
   para fijar aquí una corriente segura; PWM110 en preparación no la demuestra.
2. Verificación sin alimentación de actuadores de estado listo, SELFTEST y
   comandos de parada; comprobación supervisada del corte de ENA antes de
   liberar y de la configuración real de ocho marcas/calibración existente.
3. Autorizar explícitamente una primera prueba OA breve U0.25/FRENO500,
   PWM110, con supervisión de corriente y temperatura. Cualquier bloqueo,
   watchdog o fallo obliga a cortar y revisar, sin subir límites ni reintentar
   automáticamente.
4. Solo después de revisar esa prueba decidir si se amplía la captura dentro
   de los límites del candidato; exigir datos íntegros y suficientes antes de
   identificación, validación y eventual revisión del bloqueo PID.

Estas condiciones están detalladas en `Procedimiento_V36.md`. La entrega de
software no constituye autorización para alimentar el ensayo sostenido.

## Actualización posterior: cierre con capturas existentes

Las condiciones y pendientes anteriores reflejan su etapa histórica. El cierre
posterior se documenta en [CIERRE_PROYECTO3_ASM.md](CIERRE_PROYECTO3_ASM.md):
cuatro capturas aprobadas previas conservadas; TESTMOTOR de seis grupos y dos
PILOTO U0.25 después de ajustar sensibilidad, con 18/6 y 17/6 intervalos físicos.
La recuperación bajo freno constante persiste. R2 se usa para selección de
modelos, por lo que no se presenta como confirmación independiente.

Se demuestra y corrige una carrera entre reset y lectura de reloj, sin atribuirle
todos los abortos. Se conserva el aborto de 133.93 RPM y la evidencia del segundo
PILOTO enviado en el mismo archivo. Las simulaciones P/PI/PID usan hipótesis
explícitas y no habilitan actuación física. El paper y su PDF incorporan este cierre.
