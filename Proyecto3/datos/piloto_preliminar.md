# Resultados preliminares del banco piloto

Fuente: archivos de `CSV_reconstruidos/` e `Indice_ensayos.csv` del
paquete `Banco_Frenado_Evidencia_Experimental.zip`. El paquete conserva
también los registros TXT de los que se reconstruyeron los CSV.

| Ensayo | Archivo | RPM medias antes del corte | Intervalos válidos | Pulsos nuevos después del corte |
| --- | --- | ---: | ---: | ---: |
| Frenado a `u=0,50` | `025036_01_PILOTO_PPR1.csv` | 96,62 | 3 | 0 |
| Desaceleración libre | `024913_01_COAST_PPR1.csv` | 104,89 | 3 | 0 |

La media usa los períodos completos contenidos en los últimos 2,5 s
antes del corte con `pwm=160`, `nuevo=1`, `valido=1` y `cota=0`. Para
cada fila, el flanco final está en `t_us - edad_us` y el inicial un
`periodo_us` antes. Las tres lecturas del piloto fueron 96,46, 96,77 y
96,62 rpm. Las de desaceleración libre fueron 108,30, 103,09 y
103,27 rpm.

En el piloto se registró el corte a 6,009120 s y la orden de frenado a
6,128945 s, una separación de 119,825 ms. Este tiempo describe la
secuencia de órdenes. El instante de contacto de la zapata requeriría
una medición adicional.

Ambos ensayos usaron una marca física por vuelta. Tras el corte no hay
intervalos nuevos de velocidad medidos. Las filas marcadas con
`cota=1` se mantienen como cotas y los `nan` como datos ausentes.
Estos archivos se conservan como evidencia preliminar. El ajuste y la
validación requieren capturas con nuevos intervalos completos antes y
después de aplicar el freno.
