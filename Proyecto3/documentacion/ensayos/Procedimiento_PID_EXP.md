# PID experimental V3.7 (PIDEXP1)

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
| `UMAX` | Freno máximo del PID: 1240+86·UMAX µs; 1.0 = 1326 µs, por debajo del contacto calibrado (1350) | 0.25..1.0 |
| `UFF` | Freno inicial: precarga el integral para que la zapata toque desde el inicio | 0..0.5 |

- Un intervalo sucio del sensor (fuera de cota o inválido) ya **no aborta** el PID: se
  conserva la última velocidad buena. Siguen activos todos los cortes de seguridad: sin
  pulsos, pulso rechazado, hueco del sensor, sobrevelocidad, rueda bloqueada, tiempo
  máximo de 3 s y `X`/`!`.
- Al terminar, el firmware imprime `# PID_METRICAS` con el RMSE en rpm, el error máximo,
  el `u` medio y el % de tiempo saturado. Con eso se comparan las corridas.
- El PID sin `SOSTEN1` sigue bloqueado como antes.

## Antes de empezar

1. Flashear la nueva versión. El arranque tiene que decir `BANCO_PILOTO_V37_PIDEXP ... SELFTEST=PASS`.
2. `?` y revisar que la calibración sea `libre=1200 contacto=1350` e `inicio_contacto=1240`.
3. Revisar la mecánica: con el servo quieto en `V1283`, la zapata **no debe ceder** al
   empujarla con la mano. Si cede, esa es la causa principal del efecto transitorio.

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
