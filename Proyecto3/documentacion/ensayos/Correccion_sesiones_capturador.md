# Corrección de sesiones del capturador V3.6

Verificación de software del 2026-12-02. No constituye un ensayo físico.

## Comportamiento

El capturador mantiene una `SesionCaptura` por archivo, con estados `ESPERA`,
`ACTIVA` y `FINALIZADA`. Solo un evento `# INICIO modo=<modo real conocido>`
abre la sesión. Un inicio sin modo, desconocido o con varios campos `modo`
no permite recuperar un encabezado. Un inicio ambiguo durante la captura
produce un error para impedir la mezcla silenciosa.

En espera, todo el tráfico recibido queda en el TXT y ninguna fila, encabezado
o evento residual entra al CSV. `INICIO`, filas y `FIN` con modo `NONE` no son
ensayos y no abren ni finalizan una sesión real. Las secuencias de filas `NONE`
se descartan junto con esas filas. Un `FIN NONE` aislado no elimina una
secuencia pendiente de un ensayo real.

Dentro de la sesión activa se recupera el esquema de 23 columnas únicamente
si una fila completa pasa las validaciones de tipos y coincide con el modo
del inicio. Los encabezados idénticos posteriores se aceptan sin escribirlos
de nuevo, también cuando el primero fue recuperado. Cambiar el esquema o
modo, o recibir un segundo inicio real (incluso del mismo modo y después
del fin), produce un error. El fin real debe corresponder al modo del inicio.

Después del fin no se incorporan más filas al ensayo. Una salida sin ensayo
finalizado, una trama parcial pendiente o un error de procesamiento deja
`CAPTURA_INCOMPLETA`. Se conserva el envío explícito de `S` al salir.

Los nuevos TXT llevan `# CAPTURADOR eventos_del_ensayo_en_csv=1`. Para estos
pares CSV/TXT, `leer_ensayo.py` toma los eventos del ensayo solo del CSV;
el TXT conserva el tráfico recibido, incluidos residuos y órdenes enviadas.
Así, las secuencias, pérdidas o paradas residuales no se agregan nuevamente
desde el TXT durante la identificación o auditoría. Sin la marca, el lector
mantiene el comportamiento histórico de completar eventos desde el TXT.
No se han relajado las validaciones de integridad.

## Causa de RELEASE/NONE al enviar S en IDLE

En `firmware/BancoFrenado/Banco.h`, `command()` procesa `S` y `R` mediante
`normalStop("USUARIO")` antes de comprobar `state != IDLE`.
`normalStop()` pone el motor en cero y, si `freeUs` está entre 1200 y 1800,
ordena la posición libre y llama a `changeState(RELEASE)`, incluso desde
`IDLE`. No selecciona un modo ni reinicia los relojes o la secuencia.
Por eso el modo sigue siendo `NONE` y pueden verse tiempos y secuencias
continuados del ensayo previo.

El logger registra cualquier estado distinto de `IDLE`, de modo que genera
filas `RELEASE,NONE`. Tras 2000 ms en `RELEASE`, `tick()` emite
`# FIN modo=NONE ...` y vuelve a `IDLE`. El capturador envía `S` al salir y
solo espera 0.1 s; esta ruta explica que pueda quedar tráfico pendiente
para la siguiente apertura. La ruta depende de una posición libre válida;
sin ella, `normalStop()` deja directamente el banco en `IDLE`.
Este diagnóstico procede de lectura del código. No se modificó el firmware.

## Evidencia automatizada

| Requirement | Evidence |
| --- | --- |
| Estados y exclusión de residuos antes de INICIO | `test_recovery_requires_unambiguous_start`, `test_none_records_do_not_finish_active_session` |
| Secuencias 59/60, tiempos 67017/67117, RELEASE/NONE, FIN NONE y fragmentos USB conservados en TXT | `test_residual_fragments_then_piloto_and_duplicate_headers[normal_header]` |
| Recuperación acotada e idénticos encabezados duplicados | `test_residual_fragments_then_piloto_and_duplicate_headers[recovered_header]`, `test_recovery_requires_unambiguous_start` |
| Protección contra dos ensayos reales | `test_second_real_start_rejected_before_writing` (activo/finalizado, mismo/otro modo) |
| Modo, esquema y fin coherentes | `test_active_session_rejects_ambiguous_or_mixed_records` |
| Secuencias, pérdidas USB y filas incompletas siguen invalidando ensayos | `test_session_filter_keeps_integrity_failures`, `test_none_finish_preserves_pending_sequence` |
| FIN NONE no oculta un ensayo ausente o incompleto | `test_none_finish_cannot_make_incomplete_capture_complete` |
| Tramas parciales al salir | `test_capture_reassembles_fragments_preserves_tail_and_only_sends_stop` |
| Compatibilidad con identificación y auditoría | `test_residual_fragments_then_piloto_and_duplicate_headers` llama a `preparar_ensayo`, `validar_integridad` y `auditar`; verifica 21 filas y 8/9 intervalos |
| Compatibilidad histórica y formato de ocho columnas | `test_legacy_txt_events_still_used`, `test_legacy_capture_still_accepts_explicit_header`, `test_historical_regression_oa_and_coast` |

Desde `Proyecto3`, utilizando el entorno existente en `../build/venv`:

```powershell
New-Item -ItemType Directory -Force build | Out-Null
$env:PYTHONDONTWRITEBYTECODE = '1'
& ../build/venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider --basetemp=build/pytest-sesiones-final --junitxml=build/sesiones-tests.xml
```

Resultado: **54 passed**, salida 0. XML JUnit leído y comprobado: 54 casos,
cero fallos, errores u omisiones. Artefactos locales en `Proyecto3/build`.
También se recompilaron los arneses de escritorio con `python -m ziglang c++`
(`-std=c++17 -Wall -Wextra -Itests/stubs -Ifirmware/BancoFrenado`) y se ejecutaron:
`verificar_nucleo.exe` (selftest PASS), `verificar_seguridad.exe` (PASS)
y `verificar_logger.exe` (14 casos PASS). No se usó upload ni monitor serie.

## Captura manual

Desde `Proyecto3`, con pyserial instalado en el intérprete elegido, puerto real
del banco y un nombre de archivo nuevo para cada ensayo:

```powershell
python scripts/python/capturar.py --port COM3 --salida datos/identificacion/oa_pwm110_u025_sesionfix_r1.csv
```

Este comando abre el capturador; la configuración y el inicio de PILOTO siguen
siendo manuales. Esperar el `FIN modo=PILOTO` antes de `SALIR`. El puerto COM3
es el usado como ejemplo en el procedimiento V3.6; ajustarlo al puerto real.

Cambios de esta intervención: `scripts/python/capturar.py`,
`scripts/python/leer_ensayo.py`, `tests/test_v36.py` y este informe.
Se trabajó en la rama local existente `fix/v36-seguridad-validacion`, conservando
los cambios previos. No se modificaron firmware, controlador, calibración ni
datos históricos; no se abrió hardware, cargó un programa, ejecutó movimientos
ni publicó contenido en GitHub.
