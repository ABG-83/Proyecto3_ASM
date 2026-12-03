# PID experimental V3.9 (PIDEXP1)

Versión de prueba para ajustar el PID en el banco. Se basa en lo que muestran los
ensayos V3.6 con el motor sostenido.

## Por qué existe

Con `MPWM110` y el freno fijo, la rueda **cae y luego se recupera con el freno puesto**:

| Ensayo (OA, MPWM110) | Antes | Mínimo (~0,5 s) | ~1 s después |
|---|---|---|---|
| U0.25 r1 (220357) | ~70 rpm | 38 rpm | 52 rpm |
| U0.25 r2 (220819) | ~70 rpm | 31 rpm | 64 rpm |
| U0.50 r3 (201703) | ~75 rpm | 38 rpm | 65–76 rpm |

El efecto del freno es **transitorio**: la ganancia estática es casi 0 y además casi no
depende de U (0.25 y 0.50 bajan lo mismo). Un PID sobre esa planta tiene que seguir
subiendo `u` para mantener la rueda lenta, y si la ganancia es alta, oscila o hasta
detiene la rueda. En V3.6 el PID con `SOSTEN1` estaba además bloqueado por
`PID_PHYSICAL_ENABLED=false`.

## Qué cambia (solo con `PIDEXP1`; al encender la placa está apagado)

| Comando | Qué hace | Rango |
|---|---|---|
| `PIDEXP1` / `PIDEXP0` | Activa o desactiva el modo experimental (`PIDEXP0` restaura `UMAX0.75` y `UFF0`) | — |
| `MPWM` | Permite bajar el motor sostenido en OA y PID (KICK sigue en 110) | 80..110 |
| `UMAX` | Freno máximo del PID; en V3.8, 1.0 = P calibrado | 0.25..1.0 |
| `UFF` | Freno inicial: precarga el integral para que la zapata toque desde el inicio | 0..0.5 |

- Un intervalo sucio del sensor (fuera de cota o inválido) ya **no aborta** el PID: se
  conserva la última velocidad buena. Siguen activos todos los cortes de seguridad: sin
  pulsos, pulso rechazado, hueco del sensor, sobrevelocidad, rueda bloqueada, tiempo
  máximo de 3 s y `X`/`!`.
- Al terminar, el firmware imprime `# PID_METRICAS` con el RMSE en rpm, el error máximo,
  el `u` medio y el % de tiempo saturado. Con eso se comparan las corridas.
- El PID sin `SOSTEN1` sigue bloqueado como antes.

## V3.9: corridas del 03/12 01:50–01:53, con el cable del servo ya conectado (usar este plan)

**Corrección:** el "freno que no toca" de la sección V3.8 era el **cable del servo
suelto**, no una zona muerta. Con el servo conectado y la marca arreglada (0 descartes,
0 huecos y el patrón de 8 marcas limpio), los datos muestran:

- **El freno es muy fuerte y muy empinado.**
  - 1241–1249 µs ya baja la rueda de ~70 a 44–53 rpm.
  - En una corrida, 1243 µs casi la detiene.
  - Entre ~1260 y 1290 µs se bloquea.
  - Todo el rango útil cabe en ~20–30 µs.
- **Hay un retardo de ~0,25–0,35 s** entre que el servo se mueve y que se ve el cambio
  de velocidad. Ahí suman el viaje del servo, los intervalos de ~110 ms entre marcas y
  el medio intervalo de atraso de la medición.
- **En V3.8 había un salto en el mapa:** u=0 iba a 1225 µs y cualquier u>0 a 1240 µs o
  más. El PID alternaba 1225↔1242 y la zapata golpeaba la rueda.
- **Las ganancias KP0.02–0.04 KI0.1–0.25 terminan bloqueando la rueda**
  (`SIN_PULSOS_CON_MOTOR`).

**Cambio V3.9:**
- El mapa de PIDEXP1 ahora es **continuo**: u=0 → I−15 (1225) y u=1 → P (1350).
  Con la calibración actual, **u≈0,12 = 1240 µs** (donde empieza el contacto) y
  u=0,4 = 1275 µs.
- **Cambia el significado de U en OA:** U0.15 = 1244 µs, U0.25 = 1256 µs.

**Simulación:** el firmware completo con una planta ajustada a estos datos reproduce
la corrida real con KP0.04 KI0.25: RMSE 13–15 rpm y la rueda bloqueada. Lo que propone:

```
PPR8
LIBRE0
FRENO3000
SOSTEN1
PIDEXP1
KD0
MPWM110
RAMPA2.5
WMIN40
UMAX0.4
```

| Corrida | Ajuste | RMSE simulado |
|---|---|---|
| D1 | `KP0.012 KI0.06 UFF0.1` | 6–8 rpm |
| D2 | `KP0.012 KI0.06 UFF0.12` | 5–7 rpm |
| D3 | `KP0.015 KI0.08 UFF0.1` | 6–7 rpm |

`UFF0.1` (≈1238 µs) deja la zapata justo antes del contacto desde el inicio, así el
integral no pierde tiempo subiendo de 0. `UMAX0.4` (1275 µs) limita el freno para que no
bloquee la rueda (que es justo lo que un ABS evita).

**Antes del PID, caracterizar el freno con OA** (opcional, pero da la curva estática para el
informe): `U0.10`, `U0.12`, `U0.15` y `U0.20`, que son ≈1238, 1240, 1244 y 1250 µs.
Una corrida de cada una.

## V3.8 (histórico): corridas del 03/12 01:05–01:16, con el cable del servo suelto

1. **Con MPWM90 el freno no tocaba la rueda.**
   - En OA con U0.25 (1262 µs), la rueda siguió a ~44 rpm los 3 s completos.
   - En el PID B, `u` subió de 0 a 0.53 (1286 µs) y la velocidad no cambió nada.
   - O sea, hasta ~1290 µs la zapata no hace fuerza: hay una **zona muerta**. La
     calibración `I1240` ya no corresponde al contacto real (o la zapata se movió).
2. **Una marca se lee doble una vez por vuelta.**
   - Cada ~1,34 s, que es una vuelta a 45 rpm, aparece un par de lecturas falsas
     (~66 y ~93 rpm) en lugar de un intervalo normal.
   - Eso provocó `PERIODOS_IRREGULARES_REVISAR_SENSOR` en 5 de 7 corridas, y
     `LIMITE_RPM_SUPERADO` (203 rpm) en otra.
   - La causa es física: una cinta despegada en un borde, una arruga, suciedad, o un
     tornillo que refleja.

**Cambio V3.8 (solo con `PIDEXP1` + `SOSTEN1`):**
- `u` ahora se reparte sobre la calibración real: **u=0 → I** (empieza a rozar) y
  **u=1 → P** (frena firme). La preposición queda 15 µs antes de I.
- Se acepta cualquier calibración válida L < I < P, ya no solo 1200/1240/1350.
- OA acepta cualquier `U0..1`.
- Sin `PIDEXP1` todo sigue igual que V3.6.

### Paso 0 nuevo: arreglar la marca y recalibrar (motor apagado)

1. Revisar las 8 marcas: que ninguna esté despegada, partida o con una raya. Revisar
   también que no haya otro punto brillante en la rueda. Arreglar o reemplazar la cinta.
2. Recalibrar girando la rueda con la mano:

```
V1200
L
V1300
F+          (repetir de 10 en 10 µs hasta que la zapata FRENE firme la rueda,
             sin que el servo zumbe ni se esfuerce)
P
V<valor>    (desde P, bajar con F- hasta donde la zapata APENAS roza)
I
PIDEXP1
SOSTEN1
?
```

En `?` revisar la línea `V3.8_PIDEXP ... calibracion_ok=1 mapa_u0_us=<I> mapa_u1_us=<P>`.
Si dice `calibracion_ok=0`, repetir la calibración: tiene que cumplir L < I < P, con
P − I ≥ 10 µs.

3. Comprobar con OA a MPWM90 que ahora sí frena: `U0.3` y `U0.6`, una corrida cada una.
   Con eso se ve si el efecto se sostiene o se desvanece.

**Ojo:** con V3.8, los valores de U y UMAX significan otra cosa que en V3.7. Las ganancias
A/B/C se mantienen como punto de partida, pero no se pueden comparar directo con las
corridas de V3.7.

## Antes de empezar

1. Flashear la nueva versión. El arranque tiene que decir `BANCO_PILOTO_V39_PIDEXP ... SELFTEST=PASS`.
2. Hacer el **Paso 0 nuevo** (marca y recalibración).
3. Con el servo quieto en P, la zapata **no debe ceder** al empujarla con la mano.

## Comandos comunes de cada corrida

```
PPR8
LIBRE0
FRENO3000
SOSTEN1
PIDEXP1
KD0
```

Una corrida por archivo:

```
python scripts/python/capturar.py --port COM3 --salida datos/ajuste/brutos/pidexp_<nombre>.csv
```

## Plan (en este orden; parar si algo se ve raro)

**1. ¿El freno se sostiene con menos motor?** (OA, sin PID)

```
MPWM90
U0.25
OA
```

Nombres: `pidexp_oa_pwm90_u025_r1`, y luego `r2`. Si con PWM 90 la rueda **no recupera**
velocidad (se queda abajo), el problema era el motor y conviene hacer todo el PID con
`MPWM90`. Si recupera igual que con 110, la causa es mecánica (contacto de la zapata).
Si `MPWM90` no logra arrancar o estabilizar, probar `MPWM100`.

**2. PID con MPWM90** (bajar `WMIN` si la velocidad inicial queda cerca de 40 rpm)

```
MPWM90
RAMPA2
WMIN35
```

| Corrida | Ganancias | Idea |
|---|---|---|
| A | `KP0.03` `KI0.15` | Conservador (SIMC con la planta transitoria) |
| B | `KP0.04` `KI0.25` | Recomendado para empezar a comparar |
| C | `KP0.05` `KI0.4` | Agresivo: puede oscilar o activar BAJA_VELOCIDAD |
| D | B + `UMAX1` | Si en B el `saturado_pct` es alto |
| E | B + `UFF0.1` | Si en B la zapata tarda en tocar |

Después de `KP` y `KI` mandar `PID`. Nombres: `pidexp_pwm90_A_r1`, `pidexp_pwm90_B_r1`, …

**3. Si el paso 1 dijo que 110 sí se sostiene**, repetir B con `MPWM110 WMIN40 RAMPA2`.

**4. La mejor** se repite 3 veces (`r1..r3`) para el informe.

## Cómo leer los resultados

```
python scripts/python/analizar_pid_exp.py datos/ajuste/brutos/pidexp_*.csv
```

El script imprime una línea por corrida y guarda `<archivo>_pid.png` con la referencia,
la velocidad y `u`.

- **RMSE bajo y `u` subiendo poco a poco:** el PID está compensando el desvanecimiento. Bien.
- **`saturado_pct` alto:** al freno no le alcanza. Probar `UMAX1` o bajar `MPWM`.
- **Oscila (u sube y baja fuerte, la rueda pasa de 30 a 60 rpm):** bajar `KP` y `KI`.
- **Termina en `BAJA_VELOCIDAD_POSIBLE_BLOQUEO` o `PID_SIN_PULSOS`:** frenó de más.
  Bajar `KI` o subir `WMIN`.

## Simulación (no reemplaza el banco)

Simulación del firmware completo con una planta que imita lo medido: caída a ~36 rpm y
recuperación a ~64 rpm con U0.25. Con `RAMPA2 WMIN40` a MPWM110 y `WMIN35` a MPWM90:

| Ajuste | RMSE (rpm) | Fin |
|---|---|---|
| MPWM110, KP0.04 KI0.1 KD0.004 (ganancias del informe) | 12.6 | tiempo (no llega a la rampa) |
| MPWM110, A | 10.7 | tiempo |
| MPWM110, B | 9.3 | tiempo |
| MPWM110, C | 14.2 | SIN_PULSOS_CON_MOTOR (oscila y casi detiene la rueda) |
| MPWM90, A | 5.9 | tiempo |
| MPWM90, B | 4.5 | tiempo |
| MPWM90, C | — | BAJA_VELOCIDAD (oscila) |

Es solo una guía del orden de prueba: los valores reales salen del banco.
