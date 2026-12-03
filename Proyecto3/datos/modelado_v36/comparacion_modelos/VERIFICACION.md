# Verificación offline de la entrega

Rama comprobada: `fix/v36-seguridad-validacion`. Sólo cambios locales; no se
crearon commits, tags, releases, merge ni push. El árbol ya contenía cambios
antes de esta tarea, incluidos firmware y scripts existentes; se conservaron.

Esta tarea añadió `scripts/python/comparar_modelos.py`,
`tests/test_comparar_modelos.py` y los archivos de esta carpeta. No modificó
firmware, calibraciones, protecciones, capturas ni scripts de producción previos.
No se abrió ningún puerto ni se ejecutaron pruebas físicas. Los puertos de las
regresiones del capturador están sustituidos por objetos de prueba en memoria.

## Resultados comprobados

- Python: **92 passed**, 54 casos existentes y 38 nuevos; cero errores, fallos o
  saltos, verificados también en `build/comparacion-tests.xml` en la raíz del repositorio.
- Arnés C++ núcleo: `PASS: ControlCore selftest`.
- Arnés C++ seguridad: PASS en todos sus escenarios, incluido bloqueo del PID no validado.
- Arnés C++ logger: **14 PASS**, carga sintética sin hardware.
- Compilación PlatformIO ESP32-S3: **SUCCESS**, RAM 19704 bytes,
  flash 324497 bytes, plataforma 7.1.3 y Arduino 2.0.17. Sólo compilación.
- Reejecución completa de la comparación: los **16 artefactos generados**
  (8 archivos de resultados/informes y 8 PNG) conservaron SHA256 idéntico.
  Este archivo de verificación es adicional y no es generado por el comparador.
- **106 archivos originales** CSV/TXT/JSON inventariados con SHA256; no cambiaron
  durante ninguna ejecución. El inventario también documenta 25 CSV rechazados
  por lector/integridad, sin borrarlos ni incorporarlos al ajuste.
- Inspección visual de predicciones/residuos, perfiles y diagnóstico de marcas:
  ejes y unidades legibles, mediciones diferenciadas de predicciones y cotas.

## Cobertura de requisitos

| Requirement | Evidence |
|---|---|
| Recuperar intervalos completos respecto del evento y conservar cruces excluidos | `test_exact_event_recovers_post_interval_discarded_by_row`; `test_complete_pre_interval_in_active_row_is_kept` |
| Descartar inválidas, cotas, repetidos y datos retenidos | `test_invalid_bound_and_held_values_never_enter_fit`; `test_duplicate_pulse_is_not_a_second_observation` |
| Integridad y fronteras temporales | `test_missing_ambiguous_or_reversed_physical_events_rejected`; `test_inconsistent_physical_period_is_rejected`; `test_physical_extractor_preserves_existing_integrity_guards`; `test_physical_extractor_rejects_insufficient_post_data` |
| Condiciones PWM/PPR/U y no extrapolar | `test_incompatible_operating_conditions_rejected`; `test_domains_prohibit_extrapolation` |
| Promedio analítico por intervalo y unidades | `test_interval_average_matches_independent_integration` contra cuadratura independiente |
| Recuperación de dinámica sintética y estructuras distintas | `test_fit_recovers_known_dynamics_without_selection_data`; `test_candidate_structures_recover_distinct_known_responses` |
| Restricción de resolución explícita | `test_resolution_constraint_is_enforced_and_labeled_provisional` |
| Selección sin reajuste ni uso del tramo posterior para la base | `test_selection_anchors_only_pre_data_and_never_refits` |
| Métricas con sesgo, máximo, R² negativo e indefinido | `test_metrics_bias_max_negative_r2_and_constant_series` |
| Regresión con capturas reales, CSV/TXT y referencia inicial exacta | `test_real_counts_and_csv_txt_alignment`; `test_legacy_numbers_are_reproduced` |
| Separación de conjuntos y protección de originales | `test_manifest_duplicate_between_splits_is_rejected`; `test_output_guard_does_not_write_into_original_data` |
| Artefactos entregados, huellas y ausencia de autorización | `test_delivered_results_preserve_originals_and_never_authorize` |

Las pruebas sintéticas sólo comprueban software y nunca se mezclan con mediciones.
La revisión de calidad verificó valores numéricos y decisiones observables,
incluidos errores esperados con `pytest.raises`; no se usa el recuento de tests
como demostración de validez física. No se ejecutó un motor de mutaciones ni se
afirma cobertura exhaustiva. La corrección habría fallado con el filtro original:
el caso de regresión observa 7 periodos posteriores originales y 8 corregidos.

## Comandos exactos de PowerShell

Todos desde `D:\Progra\CentrosDeMesa\Proyecto3_ASM_entrega\Proyecto3`:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& ..\build\venv\Scripts\python.exe scripts\python\comparar_modelos.py
& ..\build\venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --basetemp=..\build\pytest_comparacion --junitxml=..\build\comparacion-tests.xml

$env:ZIG_GLOBAL_CACHE_DIR = Join-Path (Resolve-Path ..) 'build/zig-global'
$env:ZIG_LOCAL_CACHE_DIR = Join-Path (Resolve-Path ..) 'build/zig-local'
& ..\build\venv\Scripts\python.exe -m ziglang c++ -std=c++17 -Ifirmware/BancoFrenado tests/verificar_nucleo.cpp -o ../build/verificar_nucleo_audit.exe
'' | & ..\build\verificar_nucleo_audit.exe
& ..\build\venv\Scripts\python.exe -m ziglang c++ -std=c++17 -Wall -Wextra -Itests/stubs -Ifirmware/BancoFrenado tests/verificar_seguridad.cpp -o ../build/verificar_seguridad_audit.exe
& ..\build\verificar_seguridad_audit.exe
& ..\build\venv\Scripts\python.exe -m ziglang c++ -std=c++17 -Wall -Wextra -Itests/stubs -Ifirmware/BancoFrenado tests/verificar_logger.cpp -o ../build/verificar_logger_audit.exe
& ..\build\verificar_logger_audit.exe
platformio run --project-dir tests/esp32s3
```

La compilación no es una validación de placa ni una autorización de carga.
Las herramientas utilizadas ya estaban instaladas en el entorno local.
