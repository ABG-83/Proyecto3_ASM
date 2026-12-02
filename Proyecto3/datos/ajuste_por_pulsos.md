# Modelo de desaceleración por desplazamiento angular

El ajuste usa el registro de ocho marcas por revolución de
`historicos/`. Cada período óptico válido representa un desplazamiento
nominal de 45 grados. Se reconstruye el instante del último flanco como
`t_us - edad_us` y el inicial restando el período. El desplazamiento
predicho se calcula integrando la velocidad en esa ventana, con los
tiempos de corte y orden de freno del TXT. Las cotas generadas entre
flancos quedan fuera del cálculo.

Se aproxima la velocidad como constante antes del corte y lineal por
tramos después. El modelo usa la velocidad inicial estimada por el
firmware y mantiene la velocidad en cero cuando la trayectoria alcanza
ese límite. La transición de desaceleración se ubica en la orden del
servo, una hipótesis cinemática del ajuste.

| Condición de ajuste | Desaceleración efectiva (rad/s²) |
| --- | ---: |
| Giro libre, intervalo completo de COAST | 41,38 |
| Frenado a u = 0,25, intervalo mixto de OA_U025 | 48,98 |

Como comprobación se extrapoló linealmente el incremento de
desaceleración a dos corridas inmediatas reservadas. El error es el
ángulo predicho menos los 45 grados nominales.

| Corrida reservada | Ángulo predicho | Error |
| --- | ---: | ---: |
| OA_U050 | 44,53° | −0,47° |
| OA_U075 | 34,89° | −10,11° |

La ventana de OA_U050 solo incluye 14,52 ms desde la orden de freno y
es poco sensible a esa orden. El error de OA_U075 desaconseja usar la
extrapolación como ley general de frenado. Los coeficientes estimados
describen las dos condiciones de ajuste y dependen de la velocidad
inicial usada y del espaciamiento nominal de las marcas.

En V3.2, con otra calibración de servo, la ventana final cruza el corte
y contiene 10,78 ms posteriores a la orden de freno. El modelo de giro
libre predice 48,68° y la hipótesis de parada instantánea al ordenar el
freno predice 46,46°, frente a 45° nominales. La diferencia entre
ambas predicciones (2,22°) ilustra la sensibilidad de esa ventana al
freno frente al error del modelo en el tramo previo.

Desde la raíz del repositorio, con SciPy instalado, ejecutar
`python Proyecto3/scripts/python/ajustar_pulsos.py` para reproducir
los cálculos y ver los intervalos utilizados.
