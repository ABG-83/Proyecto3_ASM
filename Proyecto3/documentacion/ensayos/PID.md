> Documento histórico V3.5. Sus comandos y ganancias no están autorizados
> para el candidato V3.6. PID físico está bloqueado. Usar el
> [procedimiento vigente](Procedimiento_V36.md), que requiere identificación
> y validación experimental antes de revisar ganancias.

# V3.5: PID exploratorio de frenado con motor deshabilitado

No hay una función de transferencia identificada. Los registros recientes contienen cero intervalos completos durante los tres frenados inmediatos. COAST V3.2 contiene uno completo tras el corte. Por tanto, el PID es una hipótesis de diseño, no ajuste experimental validado.

* Se conserva V3.4, incluyendo OA y protecciones. PID requiere calibración 1200/1240/1350, PPR8, MPWM110, KICK110, KICKMS500, LIBRE0, FRENO1000.
* Preparación en 1225 us. Después de deshabilitar motor, Ubase=.25 (1262 us); U limitada a [0,.5], máximo 1283 us. Cero mantiene preposición durante ACTIVE; RELEASE vuelve a 1200 us.
* Referencia rampa 0.25 s desde velocidad inicial. Elección provisional, no tiempo de parada medido. Velocidad en rad/s, error w-ref. Actualiza solo con intervalo completo posterior al corte, sin cotas ni datos antiguos. Derivada filtrada sobre medición, integral condicional, sin windup. Ante 250 ms sin intervalo elegible, anomalías o fin del ensayo, motor apagado y liberación. Esto no implica rueda parada.
* Ganancias provisionales: P(.05,0,0), PI(.05,.02,0), PID(.05,.02,.001). Son de escala conservadora, no derivadas de una identificación. El control incluye una acción base de lazo abierto para no perder la ventana de movimiento.
* Antes de alimentar: desconectar batería motor, comprobar calibración, SELFTEST, configurar. Manos fuera, X o desconexión física si anomalía. No ejecutar con rozamiento de preposición ni forzar servo.
* Comandos: PPR8, AUTO, MPWM110, KICK110, KICKMS500, LIBRE0, FRENO1000, KP0.05, KI0, KD0, PID. Para PI/PID repetir con KI0.02 y KD0.001. Los tres se invocan por PID; ganancias quedan en el log. No modificar ganancias si no hay realimentación válida.
* PID_ORDEN inicial=1 es acción base; actualizaciones=0 significa que no hubo corrección en lazo cerrado. No contabilizar tal ejecución como validación PID.
* Capturas separadas: `python capturar.py --port COM3 --salida v35_p_01.csv`. Mantener CSV y TXT juntos. SALIR envía S.
* `datos/historicos` contiene originales disponibles y seis CSV reconstruidos. Inventario incluye ensayos fallidos; no mezclar PPR1 o pruebas de cableado con régimen PPR8. `resumen_reciente.csv` resume eventos reales, no simulación.
* MATLAB: `addpath('scripts/matlab'); R=comparar_ensayos('datos/historicos');` Métricas totales de seguimiento y detención permanecen NaN cuando faltan observaciones; métricas parciales usan exclusivamente intervalos completos. No considerar NaN como cero. Los doce ensayos finales todavía pendientes.
* Compilación Arduino IDE y validación de hardware pendientes. Autopruebas C++ del núcleo ejecutadas en host; scripts MATLAB no ejecutados en MATLAB.
