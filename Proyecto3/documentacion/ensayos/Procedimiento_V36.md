# Procedimiento V3.6: candidato de seguridad y adquisición

Este procedimiento sustituye las instrucciones de V3.6 anteriores y las de
`PID.md` para este candidato. Firmware oficial: `firmware/BancoFrenado/BancoFrenado.ino`,
que incluye `Banco.h` y `ControlCore.h`. Las otras cabeceras son la plantilla
inicial y no controlan este firmware. No cargar ni arrancar automáticamente.

## Estado y fundamento

Se conserva el motor sostenido durante el frenado (`SOSTEN1`), desactivado
por defecto (`SOSTEN0`). Las capturas históricas muestran muy pocos flancos
tras el corte. Los aproximadamente 0,15 s y 41 rad/s² proceden de un ajuste de
desplazamientos entre marcas: son estimaciones bajo un modelo de desaceleración,
no mediciones directas de velocidad instantánea, aceleración ni tiempo de parada.
Los ensayos OA históricos auditados tienen cero intervalos completos posteriores
al escalón; un intervalo que lo atraviesa no identifica por sí solo una respuesta.
Las pruebas de software usan datos sintéticos y no validan la planta física.

## Condiciones previas para autorizar la primera prueba física

La autorización queda pendiente. No hay protección de corriente del motor
verificada. Antes de energizar un ensayo sostenido, el responsable del banco
debe verificar una limitación física de corriente adecuada y sus criterios de
corte, así como alimentación, cableado y temperatura admisible del motor,
L298N y servo. Este cambio no modifica físicamente el banco ni asigna un valor
de corriente sin evidencia. La batería de 9 V y PWM110 comprobado en preparación
no demuestran seguridad con el freno aplicado. Si no se verifica esta condición,
no ejecutar `SOSTEN1` con alimentación del motor.

Con alimentación de actuadores desconectada, comprobar compilación, `SELFTEST`
PASS, estado listo y respuesta de S/R/X/!. La verificación eléctrica de ENA y
del orden de corte/liberación corresponde a una comprobación física supervisada;
las pruebas con periféricos simulados no la sustituyen. Mantener corte físico
de alimentación accesible y manos fuera de rueda y mecanismo.

Configuración comprobada: ESP32-S3, L298N, motor con reductora, batería 9 V,
MG90S, ocho marcas por vuelta y control de 20 ms. Consultar `?`: libre 1200 µs,
preposición sin roce 1225 µs e inicio de contacto 1240 µs. La escala existente
usa el extremo de calibración 1350 µs, pero el ensayo aplica como máximo U0.75
(1305 µs). No ordenar 1350 µs para volver a comprobarlo automáticamente ni
recalibrar el banco por este cambio. U0.25=1262, U0.50=1283, U0.75=1305 µs:
son posiciones nominales, no fuerzas ni pares medidos.

## Protecciones y límites del candidato

- Toda parada normal corta primero PWM del motor y después ordena liberar.
  S y R usan esta ruta. X y ! deshabilitan primero motor y luego señal del servo;
  ! se procesa incluso dentro de una orden parcial, sin esperar Enter.
- Un error de PWM del servo corta el motor antes de deshabilitar el periférico.
  Un fallo de PWM del motor fuerza parada de LEDC y ambas direcciones a LOW.
  El fallo queda enclavado con `listo=0`; no repetir arranques para ignorarlo.
- KICK/WARM y frenado sostenido OA/PID vigilan pérdida de pulsos, periodo cero,
  huecos de muestreo y pulsos rechazados. En ACTIVE también se corta si hay más
  de un pulso sin procesar, PWM alterado, periodo inválido o velocidad inferior
  a 30 rpm. Un periodo bruto superior a 120 rpm corta sin promediarlo.
- Sin ningún pulso se corta a los 800 ms desde que se energizó el motor,
  independientemente de `hasPulse`. Tras un pulso el plazo es tres veces su
  periodo, limitado a 300..800 ms. A 30 rpm y PPR8 cada marca tarda 250 ms:
  el plazo resulta 750 ms, no 800 ms constantes. Se comprueba cada 20 ms y
  depende del funcionamiento del procesador. Una ausencia no demuestra reposo.
- Rueda bloqueada o demasiado lenta es un fallo: cortar, registrar y revisar.
  No mantenerla contra el motor ni aumentar PWM o U para recuperar movimiento.
- Frenado sostenido: solo MPWM110, KICK110, PPR8, LIBRE0, WMIN>=30 rpm,
  U<=0.75 y FRENO<=3000 ms. No se amplían los límites heredados de otros modos.
  Límite global de ensayo 15 s; atraso de control mayor de 100 ms aborta.
  Estos plazos son provisionales y no limitan corriente ni garantizan seguridad
  térmica durante una detención. No hay reintento ni rearranque automático.

## Captura supervisada, después de satisfacer las condiciones anteriores

Desde `Proyecto3`, instalar pyserial en el entorno elegido e iniciar una captura
por ensayo. La carpeta de salida debe existir. Los archivos se crean en modo
exclusivo: nunca borrar ni sobrescribir una captura para repetirla.

```text
python scripts/python/capturar.py --port COM3 --salida datos/identificacion/oa_pwm110_u025_r1.csv
```

`capturar_banco.py` es una entrada al mismo capturador. No inicia movimiento;
las órdenes solo se envían al escribirlas. Al salir envía S, pero no equivale
a un corte físico. Conserva CSV y TXT, incluidos comentarios y fragmentos
incompletos al cerrar. No cerrar antes de recibir `# FIN`.

La primera prueba que podría autorizarse es OA breve, U0.25 y FRENO500,
con observación de corriente y corte físico disponible. Preparar explícitamente:

```text
PPR8
AUTO
LIBRE0
SOSTEN1
MPWM110
KICK110
KICKMS500
FRENO500
U0.25
?
```

Solo tras la autorización física se introduce `PILOTO` (OA es alias).
No interpretar estos comandos como autorización ya concedida. Esperar FIN,
revisar corriente y temperatura, y auditar el archivo. La primera captura
puede ser demasiado breve para identificar: su objetivo es comprobar el
comportamiento seguro. No subir a U0.50/U0.75 ni prolongar hasta 3 s hasta
revisar la primera prueba y sus condiciones eléctricas. Si el watchdog corta,
el ensayo falló; no es un punto normal de saturación ni una medida de cero rpm.

## Integridad y aceptación de capturas

El CSV conserva las 23 columnas históricas:

```text
t_ms,ref,w,e,u,rpm,pulsos,periodo_us,nuevo,edad_ms,valido,cota,pwm,servo_us,estado,modo,huecos,descartes,atraso_us,log_perdido,t_us,edad_us,ppr
```

Se recupera un encabezado perdido solo si coinciden las 23 posiciones, los
tipos, indicadores y nombres de estado/modo. Se anota `ENCABEZADO_RECUPERADO`;
la recuperación no reconstruye filas ni eventos perdidos. El lector también
acepta el formato histórico de ocho columnas. Lectura histórica no significa
aceptación para identificación.

Cada fila del candidato lleva un comentario `# FILA seq=N`. INICIO anuncia
`secuencias=1` y FIN declara el total `filas=N`. Se exige secuencia completa
y correspondencia con todas las filas, para detectar incluso una fila aislada
perdida sin salto visible de pulsos. El logger cuenta fallos de cola/truncación
y escribe `LOG_USB_PERDIDO` antes de la siguiente entrega USB tras omisiones.
Una caída final de USB sin reporte se detecta por FIN ausente o secuencia
incompleta. UART y USB no se bloquean mutuamente desde el lazo de control;
no hay garantía de entrega ni se inventan registros para llenar huecos.

```text
python scripts/python/auditar_captura.py datos/identificacion/oa_pwm110_u025_r1.csv
```

Para aceptar un ensayo de identificación: INICIO, un único ESCALON y FIN,
SETTLE inicial y RELEASE final, sin paradas anómalas, errores, pérdidas de USB
o cola, huecos del sensor ni descartes; reloj y PPR coherentes, sin saltos de
pulsos y sin huecos temporales mayores de 250 ms. Las filas corruptas quedan
señaladas y hacen fallar la aceptación. Se necesitan al menos dos intervalos
completos antes y cuatro después del escalón, con el mismo PWM y nivel de
entrada correspondiente. El informe cuenta ambos grupos por separado.

`t_us-edad_us` sitúa el último flanco; `periodo_us` define el intervalo que
termina allí. No usar cotas (`cota=1`), filas retenidas (`nuevo=0`) ni intervalos
que crucen cambios de estado/PWM/acción como observaciones nuevas. La velocidad
calculada por periodo es el promedio en ese intervalo, no una muestra instantánea.
La auditoría es conservadora con capturas antiguas que no tenían todos los eventos.

## Identificación y validación independiente

Después de revisar seguridad y duración, obtener al menos dos niveles distintos
de U para identificación y repeticiones independientes reservadas para validación,
sin sobrepasar los límites anteriores. Anotar en `datos/condiciones_ensayos.csv`
rutas, U, PPR8, Ts20 y la misma etiqueta de velocidad inicial para la condición.
Registrar el PWM real del CSV, no inferirlo del nombre. No mezclar condiciones
de PWM en un ajuste ni entre identificación y validación. Para una condición
futura con otro PWM se requiere revisión física, capturas y modelo separados;
el candidato actual solo permite PWM110 sostenido.

Ejemplo de rutas, con la velocidad sustituida por la etiqueta de las capturas:

```text
python scripts/python/identificar_modelo.py --velocidad 80 --salida scripts/python/modelo_pwm110_w80.json
python scripts/python/validar_modelo.py --modelo scripts/python/modelo_pwm110_w80.json --salida datos/validacion/informe_pwm110_w80.json
python scripts/python/disenar_controlador.py --modelo scripts/python/modelo_pwm110_w80.json
```

Todas las salidas de ajuste/validación son nuevas, sin sobrescritura. El ajuste
comprueba rango del Jacobiano y condición tras normalizar columnas (rechazo
por condición >1e6), además de convergencia. Este filtro numérico no prueba
identificabilidad física ni suficiencia experimental. Revisar curvas, residuos,
incertidumbre, rango de U y velocidad antes de aceptar el modelo. La validación
no reajusta la dinámica, exige PWM coincidente y rechaza copias exactas de las
capturas de ajuste. RMSE/MAE son métricas; no existe aún un umbral experimental
aprobado que permita convertirlas automáticamente en autorización.

`validado` permanece falso. El diseño rechaza la falta de modelo, parámetros
inválidos y modelos de motor apagado para el controlador sostenido. Puede
mostrar ganancias candidatas y figuras de SIMULACIÓN de un modelo identificado;
no imprime comandos ejecutables de PID ni concede aprobación física.
No hay modelo sostenido ni ganancias definitivas validadas en esta entrega.

## PID: lógica conservada y bloqueo físico

El candidato bloquea el comando PID con `PID_PHYSICAL_ENABLED=false`, incluso
si se escriben KP/KI/KD. La apertura futura de ese bloqueo requiere un cambio
revisado con identificación, validación independiente, límites de corriente y
criterios de aceptación documentados. No copiar ganancias de ejemplos antiguos.

El PID sostenido corre cada 20 ms usando la última velocidad de un intervalo
completo. No convierte retenciones en nuevas mediciones; descarta el intervalo
que atraviesa la entrada a ACTIVE. El valor inicial retenido procede del último
periodo bruto de preparación y conserva su edad real. La derivada filtrada actúa
sobre esa medición retenida, sin derivar la referencia; la integral es condicional
ante saturación y U está acotada a 0..0.75. Entradas/tiempos no finitos dan acción
cero; una anomalía de adquisición durante el ensayo detiene motor y libera.

`# PID_CICLO` registra en cada ciclo t_us, w_usada, e=w_usada-ref, ref, u,
nuevo, ciclos y actualizaciones reales. El CSV mantiene w/e/rpm del estimador
histórico (pueden ser cotas); para reconstruir el PID se usan los comentarios
PID_CICLO. El conteo de ciclos no es el conteo de marcas. La simulación no incluye
todas las protecciones de la máquina de estados y no sustituye el ensayo físico.

## Verificación de software

Ver `tests/README.md` para comandos reproducibles y
`documentacion/ensayos/Informe_V36.md` para auditoría, archivos y resultados.
No hay carga automática, modificación física, push, fusión ni cambios de tags.

## Reinicio y captura: revisión de cierre

El arranque ya limpia todo el sensor con motor ordenado a cero antes de SETTLE.
La corrección de cierre serializa reloj y GPIO del muestreador con ese reset;
no borra incidencias durante WARM ni cambia umbrales. Se requieren dos pulsos
nuevos para un periodo válido. El reset lógico no certifica rueda detenida.
SENSORRESET manual sólo se admite en reposo y motor=0; para diagnóstico manual
se mantiene la condición previa de fuentes de actuadores desconectadas.
No es necesario añadir un reset manual para sustituir el automático de arranque.

Cada repetición exige un CSV/TXT nuevo: terminar con SALIR y abrir otro nombre.
El capturador bloquea otro inicio antes de enviarlo y conserva el primer ensayo
si llega un INICIO externo tras FIN. Los abortos se conservan; no se reanuda
una captura abortada ni se elimina su evidencia para repetir.

Consultar `CIERRE_PROYECTO3_ASM.md` para los ensayos ya disponibles, la carrera
demostrada y las limitaciones causales. Esta revisión documenta y compila una
corrección local; no autoriza carga, repetición física ni desbloqueo del PID.
