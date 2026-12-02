"""Ajusta una desaceleración efectiva a partir de desplazamientos entre marcas."""

import argparse
import csv
import json
import math
import re
from pathlib import Path

from scipy.optimize import minimize_scalar


def leer_registro(carpeta, nombre):
    # Usa los eventos del TXT y el tiempo físico de cada flanco en el CSV.
    texto = (carpeta / f"{nombre}.txt").read_text(encoding="utf-8-sig")
    rpm = float(re.search(r"RPM_INICIAL=([\d.]+)", texto)[1])
    corte = re.search(r"CORTE_MOTOR t_us=(\d+)", texto)
    if corte is None:
        corte = re.search(r"t_us=(\d+) estado=FREE pwm=0", texto)
    corte_us = int(corte[1])
    freno = re.search(r"t_us=(\d+) estado=ACTIVE pwm=0 u=([\d.]+)", texto)
    inicio_freno = (int(freno[1]) - corte_us) * 1e-6 if freno else math.inf
    u = float(freno[2]) if freno else 0.0

    intervalos = []
    pulsos = set()
    with (carpeta / f"{nombre}.csv").open(encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            if (fila["nuevo"], fila["valido"], fila["cota"]) != ("1", "1", "0"):
                continue
            fin = int(fila["t_us"]) - int(fila["edad_us"]) - corte_us
            periodo = int(fila["periodo_us"])
            if fin <= 0 or periodo <= 0 or fin in pulsos:
                continue
            pulsos.add(fin)
            intervalos.append(((fin - periodo) * 1e-6, fin * 1e-6, 2 * math.pi / int(fila["ppr"])))
    return rpm * math.pi / 30, inicio_freno, u, intervalos


def desplazamiento(t, velocidad, desaceleracion):
    # Integra el tramo lineal hasta velocidad cero y evita invertir el giro.
    tiempo = min(t, velocidad / desaceleracion) if desaceleracion > 0 else t
    return velocidad * tiempo - 0.5 * desaceleracion * tiempo**2


def angulo(t, velocidad, inicio_freno, libre, total):
    # El origen temporal es el corte. La velocidad previa se aproxima constante.
    if t <= 0:
        return velocidad * t
    antes = min(t, inicio_freno)
    recorrido = desplazamiento(antes, velocidad, libre)
    if t > inicio_freno:
        restante = max(0, velocidad - libre * inicio_freno)
        recorrido += desplazamiento(t - inicio_freno, restante, total)
    return recorrido


def error_angular(intervalo, velocidad, inicio_freno, libre, total):
    # Compara ángulos en la ventana observada, incluidas las transiciones.
    inicio, fin, medido = intervalo
    return (angulo(fin, velocidad, inicio_freno, libre, total)
            - angulo(inicio, velocidad, inicio_freno, libre, total) - medido)


def ajustar(carpeta):
    # Calibra el giro libre con el intervalo completo de COAST.
    velocidad, _, _, intervalos = leer_registro(carpeta, "COAST")
    completos = [(a, b, y) for a, b, y in intervalos if a >= 0]
    if not completos:
        raise ValueError("COAST no contiene intervalos completos después del corte")
    limite = velocidad / max(b for _, b, _ in completos)
    libre = minimize_scalar(
        lambda a: sum(error_angular(i, velocidad, math.inf, a, a)**2 for i in completos),
        bounds=(0, limite), method="bounded",
    ).x

    # Estima la desaceleración total a u=0,25; reserva las otras órdenes.
    velocidad, inicio, nivel, intervalos = leer_registro(carpeta, "OA_U025")
    activos = [i for i in intervalos if i[1] > inicio]
    if nivel != 0.25 or not activos:
        raise ValueError("OA_U025 no contiene el intervalo de ajuste esperado")
    limite = max(libre, 2 * velocidad / (min(i[1] for i in activos) - inicio))
    total = minimize_scalar(
        lambda a: sum(error_angular(i, velocidad, inicio, libre, a)**2 for i in activos),
        bounds=(libre, limite), method="bounded",
    ).x
    return {"libre_rad_s2": float(libre), "total_u025_rad_s2": float(total)}


def evaluar(carpeta, modelo):
    # La extrapolación lineal se comprueba únicamente en los pilotos inmediatos.
    libre = modelo["libre_rad_s2"]
    incremento = modelo["total_u025_rad_s2"] - libre
    resultados = {}
    for nombre in ("COAST", "OA_U025", "OA_U050", "OA_U075"):
        velocidad, inicio, nivel, intervalos = leer_registro(carpeta, nombre)
        total = libre + incremento * (nivel / 0.25)
        resultados[nombre] = [
            {"inicio_ms": a * 1000, "fin_ms": b * 1000, "medido_deg": math.degrees(y),
             "predicho_deg": math.degrees(y + error_angular((a, b, y), velocidad, inicio, libre, total))}
            for a, b, y in intervalos
        ]
    # V3.2 usa otra calibración. Acota el efecto de frenar en su última ventana
    # entre dos extremos del modelo: mantener giro libre y detenerse al ordenar.
    velocidad, inicio, _, intervalos = leer_registro(carpeta, "PILOTO_V32")
    resultados["PILOTO_V32"] = [
        {"inicio_ms": a * 1000, "fin_ms": b * 1000, "medido_deg": math.degrees(y),
         "predicho_libre_deg": math.degrees(angulo(b, velocidad, math.inf, libre, libre)
                                           - angulo(a, velocidad, math.inf, libre, libre)),
         "predicho_parada_inmediata_deg": math.degrees(
             angulo(inicio, velocidad, math.inf, libre, libre)
             - angulo(a, velocidad, math.inf, libre, libre)
         )}
        for a, b, y in intervalos if a < inicio < b
    ]
    return resultados


def main():
    # El JSON registra una ley de desaceleración, en unidades angulares.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datos", type=Path,
                        default=Path(__file__).resolve().parents[2] / "datos" / "historicos")
    args = parser.parse_args()
    modelo = ajustar(args.datos)
    print(json.dumps({"modelo": modelo, "intervalos": evaluar(args.datos, modelo)}, indent=2))


if __name__ == "__main__":
    main()
