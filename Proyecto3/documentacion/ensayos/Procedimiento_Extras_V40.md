# V4.0: requisitos pendientes y puntos extra

Firmware `BANCO_PILOTO_V40_EXTRAS`. Todo lo nuevo está **apagado al encender** y solo funciona con
`PIDEXP1` + `SOSTEN1`. Con los extras apagados, el firmware hace exactamente lo mismo que la V3.9 del tag
`1.0`: se verificó corriendo 78 secuencias en las dos versiones (simulador, 3 semillas, 2 modelos de freno)
con salidas idénticas línea por línea. Si algo falla en el banco, se puede volver a flashear la V3.9 del tag.

## 1. Mañana, en este orden

1. **Batería nueva** (o fuente). Con la batería baja el mismo PWM da menos torque y todo cambia.
2. Flashear V4.0 y revisar el arranque: `BANCO_PILOTO_V40_EXTRAS listo=1 error=0 SELFTEST=PASS`.
3. `?` → `calibracion_ok=1` y la línea `V4.0_EXTRAS antibloqueo=0 ... regiones=0 perturbacion_pwm=0`.
4. **Plan básico** (14 corridas, ~10 min): lo que pide el enunciado y todavía falta.

   ```
   python scripts/python/capturar_lote.py --port COM3 --plan documentacion/ensayos/planes/plan_basico_v40.txt --carpeta datos/finales
   ```

5. **Plan de extras** (27 corridas, ~20 min), en orden de puntos:

   ```
   python scripts/python/capturar_lote.py --port COM3 --plan documentacion/ensayos/planes/plan_extras_v40.txt --carpeta datos/extras
   ```

`capturar_lote.py` pide **Enter antes de cada corrida** (`s` salta, `q` termina; Ctrl+C manda `X`).
Si el firmware rechaza una orden, esa corrida no arranca y queda marcada como `rechazada`.
Para ver el plan sin abrir el puerto: `--solo-revisar`. Nunca sobrescribe archivos.

## 2. Análisis (no tocan el banco)

Desde `Proyecto3/scripts/python`, un comando por línea (funcionan igual en PowerShell y en bash):

```
python comparar_finales.py --grupo "OA v1" ../../datos/finales/v1_oa_u020_r1.csv ../../datos/finales/v1_oa_u020_r2.csv ../../datos/finales/v1_oa_u020_r3.csv --grupo "PID v1" ../../datos/finales/v1_pid_d4_r1.csv ../../datos/finales/v1_pid_d4_r2.csv ../../datos/finales/v1_pid_d4_r3.csv --grupo "OA v2" ../../datos/finales/v2_oa_u015_r1.csv ../../datos/finales/v2_oa_u015_r2.csv ../../datos/finales/v2_oa_u015_r3.csv --grupo "PID v2" ../../datos/finales/v2_pid_d4_r1.csv ../../datos/finales/v2_pid_d4_r2.csv ../../datos/finales/v2_pid_d4_r3.csv --salida ../../datos/finales/analisis
python analizar_pid_exp.py ../../datos/finales/v1_pid_d4_r1.csv ../../datos/finales/v1_pid_d4_kd001_r1.csv ../../datos/finales/v1_pid_d4_kd003_r1.csv
python identificar_auto.py ../../datos/validacion_seguridad/v39_pidexp_diagnostico_20261203_021403.csv ../../datos/validacion_seguridad/v39_pidexp_diagnostico_20261203_021423.csv ../../datos/validacion_seguridad/v39_pidexp_diagnostico_20261203_021505.csv ../../datos/validacion_seguridad/v39_pidexp_diagnostico_20261203_021537.csv --pid ../../datos/finales/v1_pid_d4_r1.csv ../../datos/finales/v1_pid_d4_r2.csv ../../datos/finales/v1_pid_d4_r3.csv --salida ../../datos/extras/identificacion
python disenar_v40.py ../../datos/extras/identificacion/modelo_auto.json
python comparar_finales.py --grupo "OA U0.27 sin ABS" ../../datos/extras/x1_oa_u027_abs0_r1.csv ../../datos/extras/x1_oa_u027_abs0_r2.csv ../../datos/extras/x1_oa_u027_abs0_r3.csv --grupo "OA U0.27 con ABS" ../../datos/extras/x1_oa_u027_abs1_r1.csv ../../datos/extras/x1_oa_u027_abs1_r2.csv ../../datos/extras/x1_oa_u027_abs1_r3.csv --salida ../../datos/extras/x1
```

**Gráficas de la defensa y el informe:** `python generar_graficas.py` regenera las 10 figuras
(lazo abierto, curva estática, polos y ceros, Bode, PID D4, ajuste de ganancias, validación, repetibilidad,
identificación y polos SIMC/D4/viejas) en `documentacion/figuras`, con el mismo modelo identificado. Para usar
corridas nuevas, se cambian las listas `OA`, `PID` y `REP` al inicio del script.

Para los demás extras se usa el mismo `comparar_finales.py`, con un `--grupo` por configuración:

- `x3_reg0` contra `x3_reg1`;
- `x3_reg0` (TS20) contra `x2_ts100` y `x2_ts200`;
- `x4_pert_oa` contra `x4_pert_pid`.

Mientras no haya datos nuevos, `identificar_auto.py` también funciona con las corridas D4 que ya existen
(`--pid ../../datos/validacion_seguridad/D420261203_023748.csv`, etc.).

## 3. Lo básico que faltaba

| Requisito del enunciado | Qué se corre | Evidencia |
|---|---|---|
| 2.6: OA vs PID, condiciones equivalentes, ≥3 repeticiones, 2 velocidades | `plan_basico_v40.txt` (MPWM110 ≈ 73 rpm y MPWM90) | `comparar_finales.md` (RMSE, IAE, tiempo de frenado, oscilaciones, saturación, variabilidad) |
| 2.6: explicar por qué frenar más rápido no es mejor ABS | — | Párrafo automático en `comparar_finales.md`; dato real: OA U0.20 llega a 40 rpm en 1,0 s pero sigue la rampa peor (7,5 contra 4,4 rpm) |
| 2.5: estudio de los tres términos | `v1_pid_d4_kd001`, `v1_pid_d4_kd003` | Con ±6,5 rpm de ruido por marca, el derivativo amplifica ruido: justifica KD = 0 |

Si MPWM90 no estabiliza (por la batería), cambiar a MPWM100 en la línea `COMUN` de la velocidad 2.

## 4. Puntos extra

### Extra 1: antibloqueo simplificado (hasta 5 puntos). Comandos: `ABS1`, `ABSR`, `ABSV`, `ABSMS`, `ABSK`

**Qué hace:** detecta una caída anormal de velocidad o una desaceleración anormal, libera el freno
(lo lleva a la preposición, sin contacto) durante `ABSMS` ms y lo vuelve a aplicar **modulado**:
en PID reduce el integral (×`ABSK`), y en lazo abierto reaplica U·`ABSK`ⁿ. Es un antibloqueo
simplificado: **no** mide el deslizamiento rueda–vehículo.

**Detección, con umbrales justificados con los datos del 03/12:**

- **Desaceleración:** cada intervalo entre marcas se compara con el intervalo esperado a velocidad
  constante. Como las 8 marcas no están igual espaciadas (±15 %), el esperado usa **la misma marca una
  vuelta antes**: `esperado = p[k]·p[k−7]/p[k−8]`. La razón medida da:

  | Situación | Razón máxima |
  |---|---|
  | Marcha estable | 1,07 |
  | Frenadas normales con PID | 1,38 |
  | Bloqueos reales | 1,91 y 2,42 |

  Umbral `ABSR1.6`: separa limpiamente los dos casos. Se evalúa también **mientras se espera** la marca
  (si tarda más de 1,6 veces lo esperado, no hace falta que llegue).
- **Caída de velocidad:** la velocidad corregida por geometría (o su cota superior mientras no llega
  la marca) bajo `ABSV34` rpm. Ese valor queda sobre el corte de seguridad de 30 rpm y bajo el WMIN de 40.
- Con el antibloqueo activo, el corte por baja velocidad baja de 30 a 20 rpm, porque el antibloqueo
  actúa antes. El watchdog de pulsos, la sobrevelocidad y el límite de 3 s no cambian.

**Prueba comparativa** (`x1_*`): lazo abierto con U0.27 (≈1259 µs, zona de bloqueo) sin y con ABS;
PID con las ganancias viejas, que bloqueaban, sin y con ABS.

**Resultado en el simulador** (freno calibrado con la curva medida, 8 semillas):

| Caso | Sin ABS | Con ABS |
|---|---|---|
| OA U0.27 | 0/8 completas | **8/8** |
| OA U0.30 | 0/8 | 5/8 |
| PID agresivo | 6/8 | 8/8 |
| D4 | 5/8 | 8/8 |

Las pruebas de firmware cubren el disparo, la reaplicación una sola vez por intervalo, la inmunidad
a la geometría de las marcas y el piso de velocidad.

**Si en el banco no sale:** mostrar la línea `# ANTIBLOQUEO_LIBERA` (qué detectó y cuándo) y explicar
el límite físico. Si la rueda se detiene en menos de ~0,2 s (U muy alto), el servo no alcanza a soltar a
tiempo: la detección necesita al menos un intervalo entre marcas. Probar `ABSR1.5` o `ABSV36`.

### Extra 2: periodo de muestreo (hasta 3 puntos). Comando: `TS20`…`TS200`

El lazo y el servo siguen a 20 ms; el PID calcula cada Ts y retiene u (retenedor de orden cero a Ts).
Mismo KP y KI; el integral usa el dt real.

Lo que predice el análisis (`disenar_v40.py`, modelo identificado):

| Ts | Margen de fase | Margen de ganancia |
|---|---|---|
| 20 ms | 39° | 8,0 dB |
| 60 ms | 35° | 6,3 dB |
| 100 ms | 24° | 3,7 dB |
| 200 ms | 2° | 0,2 dB |

El retardo del sensor y del freno (θ_ef ≈ 0,21 s) domina, así que de 20 a 60 ms casi no cambia nada;
a 200 ms el retenedor agrega 100 ms de retardo y el lazo queda al borde. En el simulador: TS100 da
6/8 completas con RMSE 6,7, y TS200 da 4/8 con RMSE 7,5.

### Extra 3: control por regiones (hasta 3 puntos). Comandos: `REG1`, `WREG`, `KPB`, `KIB`, `KDB`

Si la **referencia** está bajo `WREG` rpm, el PID usa `KPB/KIB/KDB`; si no, KP/KI/KD. Al cambiar de
región el integral no salta (está en unidades de u). Al terminar el ensayo se restauran KP/KI/KD.

**Justificación:** la pendiente de la curva estática es ~6 veces mayor con mucho freno (velocidades
bajas). Con el mismo PI, el margen de fase cae de ~79° a 39° en la región baja. Con KPB0.010 y KIB0.08
sube a 52°. En el simulador, D4 pasa de 5/8 a **8/8** completas (+0,4 rpm de RMSE). Coincide con el
banco, donde D4 bloqueó al final 1 de cada 4 veces.

### Extra 4: rechazo de perturbaciones (hasta 2 puntos). Comandos: `PERT80..140`, `PERTMS`

A los `PERTMS` ms del frenado, el PWM del motor salta de MPWM a `PERT`. Es una perturbación
reproducible, segura (dentro de los límites de comisión) y medible: equivale a un cambio de rozamiento,
porque cambia el torque neto. Queda registrada (`# PERTURBACION`) y la protección de PWM alterado sigue
activa para cualquier cambio no programado.

En el simulador (110 → 125 a 1,8 s): en lazo abierto la rueda sube de ~64 a ~80 rpm; con PID se
mantiene cerca de la referencia (≈45 rpm) porque u aumenta.

Si quieren una perturbación física (masa añadida o roce extra), se usa el mismo plan con `PERT0` y
se anota cuándo se aplicó.

### Extra 5: identificación semiautomática (hasta 2 puntos)

- **Adquisición automática:** `capturar_lote.py` corre un plan de N corridas y guarda un archivo por
  corrida. Se probó de punta a punta contra el simulador, que ejecuta el firmware real.
- **Ajuste automático:** `identificar_auto.py` corrige la geometría de las marcas (el ruido baja de
  6,65 a 0,34 rpm), ajusta un modelo FOPDT a cada corrida de lazo abierto (promediando el modelo en
  cada intervalo, como mide el sensor) y arma la curva estática y el modelo linealizado.
- **Validación con datos nuevos:**
  - Dejar-uno-fuera en lazo abierto: 2,2 a 3,7 rpm de error en las 3 corridas de menor freno y
    8,1 rpm en la de más freno, que queda fuera del rango de las demás.
  - El modelo, armado **solo con lazo abierto**, predice las 4 corridas PID D4 (que no usó) con
    **1,6 a 3,1 rpm** en el promedio por vuelta.

Con los datos de hoy: K ≈ 25 rad/s por unidad de u, τ ≈ 0,28 s, θ ≈ 0,07 s (freno), y θ_ef ≈ 0,21 s
incluyendo el retenedor y el sensor.

## 5. Contra la rúbrica

| Categoría (peso) | Dónde está |
|---|---|
| Construcción de la planta (21 %) | Banco funcionando + protecciones del firmware; esquema y materiales en `documentacion/hardware` |
| Modelo físico, polos/ceros y muestreo (21 %) | `identificar_auto.py` → `informe_identificacion.md`: polo s = −1/τ (z = e^(−Ts/τ)), sin ceros, retardo; Ts = 20 ms justificado y comparado (extra 2) |
| Diseño del controlador digital (21 %) | `disenar_v40.py` → `informe_diseno.md`: ecuación del PI digital, SIMC, cero y polo del PI, polos del lazo cerrado en z, márgenes |
| Experimentos de ajuste y controlador (37 %) | D1–D5 + repeticiones de D4 (datos/validacion_seguridad), estudio de KD, `comparar_finales.md` con 2 velocidades × 3 repeticiones × OA/PID |
| Extras (hasta +15) | Sección 4: cada uno con datos comparativos de `plan_extras_v40.txt` |

## 6. Verificación hecha sin hardware

- **Pruebas C++:** núcleo (`selftest` con el detector de bloqueo, la geometría, el corte de 20 rpm y la
  decimación) y seguridad (17 casos nuevos de V4.0: extras apagados por defecto, rangos de los comandos,
  disparo y reaplicación del ABS, piso de velocidad, perturbación, decimación, regiones y restauración
  de ganancias).
- **Pruebas Python** (`test_v40.py`): scripts sobre los datos reales, y la captura en lote contra el
  simulador, donde sin ABS la rueda bloquea y con ABS termina.
- **Regresión:** 78 secuencias idénticas a la V3.9 con los extras apagados.
- **Planes:** las 41 corridas de los dos planes se ejecutaron en el simulador sin ninguna orden rechazada.
- **No compilado para ESP32 en este entorno** (sin acceso al toolchain de Espressif). El código nuevo es
  C++11 estándar, igual que la V3.9, que sí compiló en el banco.
