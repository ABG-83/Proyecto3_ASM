# TESTMOTOR V3.6 — resultado físico del 2026-12-02

## Resultado

Se ejecutó exactamente un TESTMOTOR después de la confirmación del usuario.
El firmware lo abortó con `SIN_PULSOS_CON_MOTOR`; se capturó hasta
`# FIN modo=TESTMOTOR perdidas=0 filas=37`. No hubo reintento, PILOTO, OA ni PID.
El banco quedó en IDLE, PWM0, SOSTEN0, PPR8 y servo_us=0. El estado es el
reportado por el firmware; no se midió eléctricamente la salida del puente.

La señal permaneció sin pulsos, flancos, descartes, huecos o transiciones cortas
durante la comprobación previa de cinco segundos con rueda declarada inmóvil.
Los pulsos observados durante una preparación anterior se conservaron en el TXT;
el usuario confirmó que no movió la rueda. Esa observación no queda resuelta
por el intervalo posterior en reposo sin actividad.

## Configuración y calibración

COM3 / 115200. SOSTEN0, PPR8, AUTO, MPWM110, KICK110, KICKMS500,
LIBRE100, FRENO1000. Calibración leída: libre1200, inicio1240, extremo1350 µs;
calibrado=1 y compensado=1; PID habilitado=0. No se cambió la calibración.
TESTMOTOR no aplica freno activo: LIBRE/FRENO son ajustes almacenados y no
representan fases de frenado ejecutadas en este modo. Todas las filas tienen U0
y servo1200 durante SETTLE/KICK/WARM/RELEASE; al acabar se deshabilita la señal.

## Secuencia y velocidad inicial

| Evento | Tiempo desde inicio |
| --- | --- |
| KICK / PWM110 | 0.511942 s |
| WARM / PWM110 | 1.011926 s |
| RELEASE / PWM0 por ausencia de pulsos | 1.331940 s |
| Primer pulso aceptado, ya en RELEASE | 1.480927 s |

Tiempo entre el evento KICK y el corte: 0.819998 s.
El primer pulso aceptado llegó 148.987 ms
después del corte. No se registraron pulsos ni periodos completos con PWM110.
No hubo RPM_INICIAL, grupos RPM_GRUPO ni tres grupos estables: **no se pudo
medir la velocidad inicial ni validar estabilidad**. No sustituir ese dato
ausente por una velocidad calculada después de detener la alimentación.

## Periodos reportados entre pulsos

Ocho pulsos aceptados hasta la última fila; siete periodos, todos en RELEASE:

| Pulso final | Periodo bruto (ms) | Estado / motor | Cota en la fila |
| --- | --- | --- | --- |
| 2 | 36 | RELEASE / PWM0 | 0 |
| 3 | 15 | RELEASE / PWM0 | 1 |
| 4 | 35 | RELEASE / PWM0 | 0 |
| 5 | 34 | RELEASE / PWM0 | 0 |
| 6 | 491 | RELEASE / PWM0 | 0 |
| 7 | 84 | RELEASE / PWM0 | 0 |
| 8 | 90 | RELEASE / PWM0 | 0 |

Mínimo 15 ms, máximo 491 ms, mediana 36 ms, media 112.143 ms.
El rango y la ubicación posterior al corte no permiten tratarlos como régimen
estable. Hay seis filas nuevas con periodo válido y sin cota. La fila del pulso3
tiene cota=1; su velocidad CSV no es una observación nueva. El periodo bruto se
conserva para diagnóstico, sin convertir su cota en una medición de velocidad.
No se ha verificado que cada flanco corresponda a una marca física.

Descartes=0 y huecos de muestreo=0 en las 37 filas. Esto no prueba ausencia
de perturbaciones: una consulta posterior mostró 15 pulsos, 61 flancos y
63 transiciones cortas, con min_high_us=min_low_us=1000. Los contadores fueron
iguales en dos consultas separadas por al menos dos segundos. Los siete pulsos
posteriores a la última fila carecen de intervalos individuales registrados y
no se reconstruyen. La actividad corta confirma que el contador de descartes
no describe por sí solo toda la calidad de la señal.

La captura no distingue por sí sola arranque lento, lectura óptica deficiente,
interferencias o movimiento residual. No se atribuye una causa física definitiva
ni se amplían PWM, límites de velocidad o plazos del firmware a partir de ella.

## Integridad de captura

- 37 filas de ensayo reconocibles, de 23 columnas, leídas por el lector común.
- Secuencias FILA1..37 completas, sin duplicados ni huecos; FIN declara 37.
- Cero filas de datos de ensayo inválidas; un fragmento inválido de respuesta
  de estado después de FIN quedó marcado FILA_INVALIDA en el CSV y preservado
  en el TXT. También hubo una respuesta de estado concatenada/truncada.
- Se perdió el encabezado original: el capturador recuperó el esquema de 23
  columnas de la primera fila válida y dejó anotación explícita.
- No llegó INICIO ni el evento inicial de SETTLE. Sí llegaron KICK, WARM,
  RELEASE, DETENIDO y FIN. No hay ESCALON: no corresponde a este TESTMOTOR.
- El dispositivo notificó LOG_USB_PERDIDO total=7. Son mensajes omitidos,
  no una afirmación de siete filas CSV perdidas. Aunque FILA1..37 está completa,
  la captura perdió metadatos y tiene respuestas truncadas: USB NO aceptado.
- log_perdido=0 en las filas y perdidas=0 en FIN: no se detectó pérdida de cola
  del logger. Esto no contradice las pérdidas USB independientes.
- Atraso_us reportado: máximo 852 µs en las filas.

Se conservaron CSV y TXT sin reparar ni eliminar contenido. El archivo JSON
adjunto incluye resultados, periodos, secuencias y hashes de los originales.
La lectura del CSV es posible, pero el ensayo no es válido para identificación
ni demuestra el funcionamiento normal de TESTMOTOR hasta régimen estable.

## Estado final y alcance

La última consulta completa de estado confirma listo1, modoNONE, estadoIDLE,
PWM0, servo_us0 y PPR8. Se confirmó SOSTEN0 después del ensayo. Sensor en reposo:
rpm0 y valido0; estos valores no demuestran por sí solos parada mecánica.
Se verificaron los hashes de las fuentes: no se modificó el firmware instalado.
No se cambiaron ganancias, calibración o límites y no se publicó en GitHub.
No se realizaron más arranques. Antes de repetir, corresponde revisar la
ausencia de pulsos durante alimentación y la integridad del canal USB.
