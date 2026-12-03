# Proyecto Grupal 2 – Control de frenado con PID digital

Banco de frenado: un motor DC hace girar la rueda, un servomotor MG90S la frena con una zapata y una ESP32-S3 mide la velocidad con un sensor KY-033 y ejecuta un PID discreto que sigue una referencia de velocidad decreciente.

Entrega y defensa: **2 de diciembre de 2026, 11:50 pm**.

## Estructura y responsables

```
Proyecto3/
├── firmware/BancoFrenado/      Firmware de la ESP32-S3 (Arduino-ESP32 3.x)
│   ├── BancoFrenado.ino        Lazo principal sin delay()             → D integra
│   ├── Config.h                Pines, Ts y límites                    → todos (avisar)
│   ├── Sensor.h                Medición de velocidad                  → A
│   ├── Actuadores.h            Motor y servo                          → A
│   ├── Antibloqueo.h           Extra: antibloqueo simplificado        → A
│   ├── Registro.h              Formato CSV de salida                  → B
│   ├── Referencia.h            Rampa de velocidad decreciente         → C
│   ├── Control.h               PID digital con anti-windup            → C
│   └── Ensayos.h               Máquina de estados y comandos serie    → D
├── scripts/
│   ├── python/
│   │   ├── capturar.py         Captura del puerto serie a CSV         → B
│   │   ├── leer_ensayo.py      Lector común de CSV                    → B
│   │   ├── identificar_modelo.py Ajuste del modelo de la planta        → B
│   │   └── validar_modelo.py  Validación con capturas independientes → B
│   └── matlab/
│       ├── disenar_controlador.m Diseño en Laplace y Z                → C
│       ├── metricas.m          IAE, RMSE, tiempo de frenado...        → D
│       └── comparar_ensayos.m  Lazo abierto contra PID                → D
├── datos/
│   ├── identificacion/         Ensayos a lazo abierto para el ajuste  → B
│   ├── validacion/             Ensayos NO usados en el ajuste         → B
│   ├── ajuste/                 Pruebas intermedias del PID            → D
│   ├── finales/                3 repeticiones × 2 velocidades × OA/PID → D
│   └── extras/                 Datos de los puntos extra              → quien lo haga
└── documentacion/
    ├── hardware/               Esquema eléctrico y materiales         → A
    └── paper/                  Paper IEEE (máximo 4 páginas)
        ├── main.tex            No editar sin avisar
        ├── referencias.bib     Cada quien agrega sus referencias
        └── secciones/          Un archivo por sección (ver main.tex)
```

## Reglas del grupo

- **Una rama por persona desde `develop`**, por ejemplo `feature/planta`, `feature/identificacion`, `feature/control` y `feature/ensayos`. Cuando algo funcione: pull request o merge a `develop`.
- **Commits pequeños y frecuentes, desde la cuenta de cada quien.** El profe revisa el avance incremental y el trabajo en equipo.
- **Cada quien edita sus archivos.** Si hay que tocar un archivo ajeno o `Config.h`, se avisa primero.
- **Nombre de los datos:** `modo_parametro_repeticion.csv`, por ejemplo `oa_u050_w120_r1.csv` o `pid_a4_w120_r2.csv`.
- **Al final:** merge de `develop` a `main` y crear el tag `proyecto2-v1.0`.

## Compilar el firmware

Arduino IDE con el paquete esp32 de Espressif 3.x, placa **ESP32S3 Dev Module** (USB Mode = Hardware CDC and JTAG, USB CDC On Boot = Enabled), y abrir `firmware/BancoFrenado/BancoFrenado.ino`.

**El firmware que corre es `Banco.h` + `ControlCore.h` (V3.6).** `BancoFrenado.ino` solo incluye `Banco.h`. Los archivos `Sensor.h`, `Actuadores.h`, `Ensayos.h`, `Registro.h`, `Referencia.h`, `Control.h` y `Antibloqueo.h` son la plantilla modular inicial y **no se compilan**; el PID que se usa es `control::PID` en `ControlCore.h`.

V3.6 agrega el modo de **motor sostenido** (`SOSTEN1`): el motor queda con PWM constante durante el frenado para obtener más intervalos completos; ~0,15 s al cortar es una estimación del ajuste histórico, no una medición directa de parada. El candidato arranca en SOSTEN0 y mantiene PID físico bloqueado hasta revisión experimental. Comandos y pasos en [`documentacion/ensayos/Procedimiento_V36.md`](documentacion/ensayos/Procedimiento_V36.md).

V3.7/V3.8 agregan un **PID experimental** (`PIDEXP1`, apagado al encender): habilita el PID con `SOSTEN1`, permite `MPWM80..110`, mapea u=0→I y u=1→P sobre la calibración real (V3.8), agrega `UMAX` y `UFF` (freno inicial), y registra `# PID_METRICAS`. Motivo, plan de corridas y lectura de resultados en [`documentacion/ensayos/Procedimiento_PID_EXP.md`](documentacion/ensayos/Procedimiento_PID_EXP.md); resumen con `scripts/python/analizar_pid_exp.py`.

**V4.0 (puntos extra y experimentos finales)**: antibloqueo simplificado (`ABS1`), periodo de muestreo del PID (`TS20..200`), control por regiones (`REG1`, `KPB/KIB/KDB`, `WREG`) y perturbación reproducible (`PERT`, `PERTMS`); todo apagado por defecto y solo con `PIDEXP1`+`SOSTEN1`. Scripts nuevos: `capturar_lote.py` (planes de corridas), `identificar_auto.py` (identificación semiautomática con validación), `disenar_v40.py` (polos, ceros y márgenes), `comparar_finales.py` (lazo abierto vs PID), `generar_graficas.py` (todas las figuras de la defensa) y el simulador `tests/simulador`. Procedimiento, umbrales y planes en [`documentacion/ensayos/Procedimiento_Extras_V40.md`](documentacion/ensayos/Procedimiento_Extras_V40.md).

## Formato del registro de ensayos

El puerto serie usa 115200 baudios y cada CSV contiene un solo ensayo. El
firmware V3.x escribe 23 columnas:

`t_ms,ref,w,e,u,rpm,pulsos,periodo_us,nuevo,edad_ms,valido,cota,pwm,servo_us,estado,modo,huecos,descartes,atraso_us,log_perdido,t_us,edad_us,ppr`

`ref`, `w` y `e = w - ref` en rad/s; `u` entre 0 y 0.75 en el candidato; `pwm` del motor;
`nuevo=1` cuando llegó una marca; `cota=1` cuando `w` es solo una cota (marca
atrasada); `t_us - edad_us` es el instante de la última marca. Las líneas
`#` son eventos (`# ESCALON`, `# FRENO_SOSTENIDO`, `# PID_CICLO`, `# FILA seq=N`, `# FIN`...).
`leer_ensayo.py` acepta este formato y también el de 8 columnas de `Registro.h`.

Desde `Proyecto3`, con `pyserial` instalado, iniciar la captura con
`python scripts/python/capturar.py --port COM4 --salida datos/identificacion/oa_u050_w120_r1.csv`.
La captura conserva también un TXT con el intercambio serie. En Python,
`from leer_ensayo import leer_ensayo` permite cargar el registro desde los
scripts de `scripts/python`. La llamada `muestras, eventos = leer_ensayo(archivo)`
devuelve las filas con sus tipos numéricos, el campo `t` en segundos y los
comentarios del registro. El procedimiento de ajuste en Python está en
[`datos/README.md`](datos/README.md).

La auditoría de una captura V3.6 se ejecuta con `scripts/python/auditar_captura.py`. Las secuencias y el total de filas de FIN detectan pérdidas sin modificar las 23 columnas. Véase [Informe V3.6](documentacion/ensayos/Informe_V36.md) para el registro histórico de preparación.

## Cierre local V3.6

El [informe de cierre](documentacion/ensayos/CIERRE_PROYECTO3_ASM.md) reúne la
corrección de la carrera de reset, el capturador de un ensayo por archivo,
las nuevas capturas separadas por sensibilidad y las simulaciones P/PI/PID.
Los modelos siguen sin validación física; PID permanece bloqueado.

Desde `Proyecto3`, `& .\scripts\Verificar-CierreV36.ps1` regenera análisis,
tablas, figuras, pruebas, compilación sin carga y el
[paper de cuatro páginas](documentacion/paper/Proyecto3_ASM_cierre.pdf).
Los resultados posteriores están en `datos/modelado_v36/cierre_v36/` y los
anteriores se conservan en `datos/modelado_v36/comparacion_modelos/`.
