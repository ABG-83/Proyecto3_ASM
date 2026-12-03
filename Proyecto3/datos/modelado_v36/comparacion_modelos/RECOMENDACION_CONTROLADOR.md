# Recomendación para el controlador V3.6

No avanzar a sintonía física P/PI/PID con estas capturas. Ningún modelo queda
validado; no se generan ganancias ni se habilita el PID físico.
Sí puede avanzarse a especificar requisitos y simulaciones de incertidumbre
offline, sin atribuirles validación experimental.

1. Fijar primero la reconstrucción por eventos y diagnosticar el sensor. Medir
   separación de ocho marcas contra una referencia angular/encoder externo,
   conservando siempre periodo bruto y protecciones. No calibrar con el ajuste.
2. Capturar en una futura campaña autorizada referencias U0 durante la misma
   ventana posterior, para separar deriva de efecto del freno; repetir U0.25 y
   U0.50 varias veces (al menos cinco como punto de partida, no garantía estadística),
   alternando orden y documentando temperatura, posición/contacto y velocidad inicial.
3. Tras evaluar límites seguros, observar más tiempo con varios periodos después
   del supuesto retardo y varias vueltas en régimen; no ampliar duración por este
   informe automáticamente. La ventana de 1 s deja muy poco tramo tras L~0.65 s.
4. Para resolver Tau menor que ~0.1 s hace falta una referencia más rápida y
   geométricamente conocida. Más filas USB o Ts=20 ms no crean mediciones nuevas.
   A baja velocidad el periodo crece; la retención y el promedio introducen edad
   variable. El promedio de ocho marcas mejora geometría a costa de casi una vuelta
   de demora y no es una solución automática para realimentación rápida.
5. Fijar estructura, método y criterios de aceptación antes de reservar nuevas
   capturas independientes. Esta validación ya participa en selección. Exigir
   reproducibilidad, residuos sin estructura explicable y error compatible con
   requisitos de seguimiento/seguridad que todavía deben definirse.

Sólo se conocen dos niveles, en PWM110 y velocidades previas efectivas cercanas
a las capturadas, no todo el rango indicado por la consigna de 100 rpm. M5 se
restringe estrictamente a U0.25. M6 no permite afirmar ley continua ni extrapolar
a U0.75. Una única captura de ajuste por nivel no distingue bien no linealidad,
histéresis, cambios de contacto y variabilidad experimental.

Cuando exista evidencia suficiente, comparar P y PI en una familia de plantas
con incertidumbre en ganancia, retardo, dinámica y sensor, incluyendo saturación,
acción unilateral del freno, antiwindup y edad variable de la medida. P puede
ser simple pero dejar error estacionario; PI puede eliminarlo en el rango
alcanzable y requiere evaluar saturación. PID completo no se justifica por
estos datos: la derivada amplifica la modulación de marcas, y no hay evidencia
de polos adicionales identificables. El retardo aporta fase -ωL y limita ancho
de banda y estabilidad; sustituir Tau por la resolución del sensor no elimina L.

Conviene estudiar robustez frente a familias de plantas y limitar banda de
control después de caracterizar la incertidumbre. No afirmar que un diseño
robusto ya tiene garantías sin un conjunto de incertidumbre sustentado.
No aplicar automáticamente SIMC con la Tau subresuelta ni sumar retardos de
medición dos veces: aquí el predictor ya promedia por intervalo, mientras que
el lazo real además recibe cada promedio al cierre y lo retiene hasta otra marca.
