# Ensayos a lazo abierto para identificar la planta

Usar dos velocidades iniciales, baja y alta, que el banco pueda alcanzar
de forma repetible. Elegir tres niveles de frenado dentro del recorrido
calibrado y conservar los mismos niveles para ambas velocidades. Anotar
los valores reales antes de comenzar.

| Velocidad inicial | Freno bajo | Freno medio | Freno alto |
| --- | --- | --- | --- |
| Baja | Ajuste y repetición de validación | Ajuste y repetición de validación | Ajuste y repetición de validación |
| Alta | Ajuste y repetición de validación | Ajuste y repetición de validación | Ajuste y repetición de validación |

Guardar cada ejecución de ajuste en `identificacion/` y las repeticiones
independientes en `validacion/`. Si el banco lo permite, registrar también
una desaceleración libre (`u=0`) por velocidad para observar la caída de
velocidad atribuible al rozamiento del banco.

## Captura

Antes de ensayar, comprobar que el firmware emite el encabezado CSV y
registra cuándo se corta el motor, cuándo se aplica el freno y cuándo
termina el ensayo. Verificar que se pueda registrar la velocidad inicial
medida y que haya marcas nuevas durante el frenado. Mantener documentado
el intervalo entre el corte del motor y la aplicación del freno.
El ajuste necesita al menos dos intervalos completos entre marcas con el
motor apagado antes del escalón y cuatro después, mientras el disco sigue
girando y la orden de freno se mantiene fija.

Desde `Proyecto3`, abrir una captura para cada ejecución. Este comando
solo ejemplifica la ruta y el nombre de archivo:

```text
python scripts/python/capturar.py --port COM4 --salida datos/identificacion/oa_u050_w120_r1.csv
```

En el nombre, `u050` representa `u=0.50`, `w120` la consigna inicial de
120 rpm y `r1` la primera repetición. Guardar la repetición independiente
con otro número y en `validacion/`.

Completar una fila por ensayo en `condiciones_ensayos.csv`. En `archivo`
usar la ruta relativa a `datos/`, incluida la carpeta que indica si el
ensayo se usa para ajuste o validación. Registrar la consigna y la
velocidad medida en rpm justo antes de aplicar el freno, `u` entre 0 y
1, el número de marcas por vuelta y el periodo configurado en ms.
Anotar en microsegundos los pulsos calibrados para `u=0` y `u=1`.
Registrar en `observaciones` cualquier incidencia durante la ejecución.

## Revisión antes del ajuste

Comprobar con `leer_ensayo.py` que el CSV contiene un solo ensayo `OA`,
con tiempo creciente y muestras legibles. Revisar que las transiciones
de `pwm` y `u` coincidan con sus eventos y que el PWM del motor sea el
mismo antes y después del escalón (motor sostenido en V3.6, ver
`documentacion/ensayos/Procedimiento_V36.md`). Usar `nueva` para distinguir las mediciones
del sensor de las filas que solo repiten el último valor. Mantener los
ensayos de validación fuera de la estimación de parámetros.

## Ajuste por velocidad inicial

Instalar `numpy` y `scipy`. Con las capturas reales y la plantilla de
condiciones completada, ejecutar desde `Proyecto3`:

```text
python scripts/python/identificar_modelo.py --velocidad 120
```

Sustituir `120` por la consigna inicial de las capturas. El script ajusta un
modelo incremental local `-K exp(-Ls)/(tau s + 1)` por velocidad inicial.
Compensa la caída libre de velocidad con una pendiente local y compara
promedios calculados entre marcas, igual que el sensor. El retardo es
efectivo y su interpretación depende del intervalo entre marcas.

El resultado por defecto es `scripts/python/modelo_planta.json`, que puede
cargar el diseño del controlador en Python. Para ajustar otra condición
sin reemplazar el primer modelo, indicar un archivo diferente con
`--salida`. El JSON incluye los polos, ceros, error de ajuste y caída
estimada por nivel. Comparar esas caídas para buscar indicios de zona
muerta o saturación. Con pocos niveles, los umbrales quedan por determinar.
El estado del modelo se guarda como pendiente de validación.

## Validación con capturas nuevas

Capturar las repeticiones en `datos/validacion/` con `capturar.py` y
agregarlas a `condiciones_ensayos.csv` con esa ruta. Para cada modelo,
ejecutar desde `Proyecto3`:

```text
python scripts/python/validar_modelo.py --modelo scripts/python/modelo_planta.json --salida datos/validacion/informe_w120.json
```

El script selecciona ensayos de la misma consigna inicial y comprueba que
sus órdenes de frenado estén dentro del rango ajustado. Usa las marcas
previas al escalón para fijar el nivel inicial de cada predicción. Conserva
la ganancia, la constante de tiempo, el retardo y la deriva del ajuste
original. El informe incluye velocidad medida y predicha, RMSE y MAE por
ensayo y RMSE conjunto. Los tiempos de las series son los puntos medios
de los intervalos del sensor, relativos a la aplicación del freno.
Revisar las series y sus errores antes de declarar válido el modelo.

## Candidato V3.6 de seguridad y validación

Antes de ajustar, ejecutar `scripts/python/auditar_captura.py ARCHIVO.csv`.
Se conservan todos los originales CSV/TXT. Encabezado recuperado no significa
captura reconstruida: se exigen INICIO, ESCALON, FIN, secuencias completas y
ausencia de fallos. Las cotas de velocidad no cuentan como observaciones nuevas.
Identificación y validación deben tener exactamente el mismo PWM sostenido;
usar nombres de modelo e informe que incluyan PWM y condición. El ajuste informa
intervalos completos y condición del Jacobiano escalado; las métricas no
autorizan ganancias. El diseño solo produce candidatos de simulación y PID
físico permanece bloqueado. El procedimiento vigente es
[Procedimiento_V36.md](../documentacion/ensayos/Procedimiento_V36.md).
`comprobar_piloto.py` y `ajustar_pulsos.py` conservan su finalidad histórica de
motor cortado; no aceptan ni validan el protocolo sostenido actual.

## Cohortes de cierre

`modelado_v36/cierre_v36/` referencia explícitamente las capturas posteriores
al ajuste de sensibilidad de `validacion_seguridad/`: R1 `220357` para ajuste,
R2 `220819` para selección y TESTMOTOR `215747` sólo para diagnóstico. TESTMOTOR
usa 1200 us y PILOTO 1225 us; no se fusionan como un mismo punto U0.
Los cuatro ensayos aprobados anteriores y los abortados permanecen intactos.
Los manifests SHA256 y decisiones están en los JSON del cierre.
La selección de modelos sobre R2 consume su independencia confirmatoria.
Ver [informe de cierre](../documentacion/ensayos/CIERRE_PROYECTO3_ASM.md).
