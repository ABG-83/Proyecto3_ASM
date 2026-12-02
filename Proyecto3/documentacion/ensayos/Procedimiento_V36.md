# Procedimiento V3.6: ensayos con motor sostenido

## Por qué cambia el protocolo

Con el motor cortado, la caja reductora detiene la rueda en unos 0,15 s
(41 rad/s² medidos en `datos/historicos/COAST`). El freno solo agrega un 18 %
y no queda tiempo para medir ni para controlar: los ensayos V3.5 tuvieron cero
intervalos completos durante el frenado y el PID no hizo ninguna corrección.

En V3.6 el motor **no se apaga durante el frenado**: queda con un PWM bajo y
constante (`MPWM`) y el freno trabaja contra él. La velocidad baja a un nuevo
valor estable en lugar de pararse de golpe. El enunciado lo permite: la
alimentación del motor "debe poder reducirse o desconectarse de manera
controlada". Mencionarlo al profesor al presentar.

Secuencia de cada ensayo: arranque con `KICK` → PWM sostenido `MPWM` hasta
velocidad estable (5 s o más) → frenado (escalón o PID) con el motor todavía
en `MPWM` → al terminar se apaga el motor y se libera el freno.

## Antes de alimentar

1. Arduino IDE: ESP32S3 Dev Module, USB Mode = Hardware CDC and JTAG,
   USB CDC On Boot = Enabled. Abrir `firmware/BancoFrenado/BancoFrenado.ino`,
   compilar y cargar con la batería del motor desconectada.
2. Monitor o captura: `SELFTEST` debe responder `PASS` y `?` debe mostrar
   `libre=1200 contacto=1350` e `inicio_contacto=1240`. No recalibrar si ya está así.
3. Manos lejos de la rueda. `S` detiene y libera; `X` o `!` cortan todo.

## 1. Elegir el PWM sostenido (unos 10 minutos)

Configuración común (una vez por encendido):

```text
PPR8
LIBRE0
SOSTEN1
KICK110
KICKMS500
FRENO3000
```

Probar con `MPWM90`, luego `U0.25` y `PILOTO`. Repetir con `U0.50` y `U0.75`.
Revisar en las filas `ACTIVE` del CSV cuánto baja la velocidad (columna `rpm`):

- Buen PWM: con U0.25 baja de forma visible y con U0.75 baja mucho o casi se para.
- Si casi no baja: bajar `MPWM` (por ejemplo 80 o 70).
- Si la rueda no arranca o no estabiliza (`NO_ALCANZO_RPM_ESTABLE_SEGURA`):
  subir `MPWM`. La velocidad estable debe quedar entre 30 y 120 rpm.

Si el freno detiene la rueda contra el motor, el firmware lo detecta y corta
(`RUEDA_DETENIDA_MOTOR_SOSTENIDO`): no es un error, indica que ese U satura.

## 2. Ensayos a lazo abierto (identificación y validación)

Con el `MPWM` elegido fijo para todos los ensayos, una captura por ensayo:

```text
python scripts/python/capturar.py --port COM3 --salida datos/identificacion/oa_u025_r1.csv
```

Dentro de la captura: `U0.25`, `PILOTO`, esperar `# FIN`, `SALIR`.

| Carpeta | Ensayos |
| --- | --- |
| `datos/identificacion/` | U0.25, U0.50 y U0.75, una vez cada uno |
| `datos/validacion/` | U0.25, U0.50 y U0.75, otra vez cada uno |

Agregar una fila por ensayo a `datos/condiciones_ensayos.csv`. En
`w_objetivo_rpm` poner la misma etiqueta para todos los ensayos de esta
condición: el valor de `# RPM_INICIAL` redondeado (por ejemplo `55`).

```text
python scripts/python/identificar_modelo.py --velocidad 55   (si ya existe modelo_planta.json, borrarlo antes)
python scripts/python/validar_modelo.py --salida datos/validacion/informe_w55.json
python scripts/python/disenar_controlador.py --wmin 30 --rampa 3
```

El último imprime las ganancias, los polos y ceros, y los comandos exactos
para el banco. Las figuras quedan en `documentacion/paper/figuras/`.

Estos seis ensayos también son la parte de lazo abierto de los ensayos finales
si se repiten con la misma velocidad inicial.

## 3. PID

Con los comandos que imprimió `disenar_controlador.py`, por ejemplo:

```text
KP0.1425
KI0.4906
KD0
RAMPA3
WMIN30
FRENO4500
PID
```

Requisitos que revisa el firmware: calibración 1200/1240/1350, `PPR8`,
`LIBRE0`, `SOSTEN1`, `0 < KP <= 3`, `KI <= 3`, `KD <= 0,5` y
`FRENO >= RAMPA + 500 ms`.

En el registro:
- `# PID_SOSTENIDO_INICIO` muestra w0, wmin, la rampa y las ganancias.
- `# PID_ORDEN` aparece en cada medición nueva (cada marca).
- `# PID_RESULTADO actualizaciones=N` debe tener N mayor que cero.

El PID corre cada 20 ms. Entre marcas usa la última velocidad medida, y la
acción de frenado queda limitada a u ≤ 0,75 (el punto más alto verificado del servo).

## 4. Ensayos finales (sección 2.6)

Dos velocidades iniciales (dos valores de `MPWM`) × 3 repeticiones ×
(lazo abierto y PID), en `datos/finales/`. Lazo abierto con un U fijo; PID con
las ganancias finales del ajuste.
