"""Ajusta un modelo local del frenado con ensayos OA de identificación."""

import argparse
import csv
import json
import re
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from leer_ensayo import leer_ensayo, validar_integridad

AQUI = Path(__file__).resolve().parent


VENTANA_PREVIA_S = 2.0   # intervalos previos al escalón que se usan para fijar la base


def instante_escalon(muestras, eventos):
    """Instante del escalón en el reloj del CSV y su índice de fila."""
    i0 = next(
        (i for i, fila in enumerate(muestras) if fila["u"] > 0 and i > 0 and muestras[i - 1]["u"] == 0),
        None,
    )
    if i0 is None:
        raise ValueError("falta la transición de freno libre a aplicado")
    # El firmware V3.x registra el instante exacto de la orden al servo.
    if "t_pulso" in muestras[0]:
        pasos = [re.search(r"# ESCALON t_us=(\d+)", e) for e in eventos]
        pasos = [p for p in pasos if p]
        if not pasos:
            pasos = [re.search(r"PILOTO_EVENT t_us=(\d+) estado=ACTIVE", e) for e in eventos]
            pasos = [p for p in pasos if p]
        if len(pasos) != 1:
            raise ValueError("falta evento de escalon unico")
        origen = int(pasos[0].group(1)) / 1e6
        if not muestras[i0-1]["t"] <= origen <= muestras[i0]["t"]:
            raise ValueError("evento de escalon fuera de la transicion registrada")
        return origen, i0
    return muestras[i0]["t"], i0


def preparar_ensayo(archivo, nivel):
    """Extrae el escalón y los intervalos completos entre marcas del sensor.

    Sirve con el motor sostenido (PWM constante durante el frenado, V3.6) y
    con el motor apagado (V3.5): exige que el PWM sea el mismo antes y después
    del escalón, para que el único cambio de entrada sea el freno.
    """
    muestras, eventos = leer_ensayo(archivo)
    validar_integridad(muestras, eventos)
    if muestras[0]["modo"] != "OA":
        raise ValueError(f"{archivo}: se esperaba un ensayo OA/PILOTO")
    try:
        origen, i0 = instante_escalon(muestras, eventos)
    except ValueError as exc:
        raise ValueError(f"{archivo}: {exc}") from exc
    u = muestras[i0]["u"]
    pwm = muestras[i0]["pwm"]
    if pwm and any(m.get('ppr') != 8 for m in muestras):
        raise ValueError('El modelo sostenido requiere PPR8 confirmado en todas las filas')
    if not np.isclose(u, nivel, rtol=0, atol=1e-6):
        raise ValueError(f"{archivo}: el nivel registrado ({u}) difiere de la plantilla ({nivel})")

    datos = []
    if "t_pulso" in muestras[0]:
        # Firmware V3.x: cada fila nueva cierra un intervalo [t_pulso - periodo, t_pulso].
        segmento = muestras[0]["t"]
        anterior = None
        pulsos = set()
        for fila in muestras:
            if anterior and any(fila[k] != anterior[k] for k in ("pwm", "estado", "u")):
                segmento = fila["t"]
            anterior = fila
            despues = fila["t"] >= origen
            if despues and (fila["u"] != u or fila["pwm"] != pwm or fila["estado"] != "ACTIVE"):
                break
            if not fila["nueva"] or fila["pwm"] != pwm:
                continue
            fin = fila["t_pulso"] - origen
            inicio = fin - fila["periodo_s"]
            # Timestamp resolution is one microsecond; remove float roundoff at zero.
            if abs(inicio)<1e-9:inicio=0.0
            if abs(fin)<1e-9:fin=0.0
            if fila["t_pulso"] in pulsos:
                continue
            pulsos.add(fila["t_pulso"])
            if inicio < 0 < fin or fila["t_pulso"]-fila["periodo_s"] < segmento-1e-9:
                continue
            if inicio < -VENTANA_PREVIA_S:
                continue
            if not despues and (fila["u"] != 0 or fila.get("estado") not in ("WARM", "FREE")):
                continue
            ppr = fila["ppr"]
            datos.append((inicio, fin, 2 * np.pi / (ppr * fila["periodo_s"])))
    else:
        # Registro.h: el flanco nuevo cierra un intervalo desde el flanco anterior.
        anterior = None
        for fila in muestras:
            if fila["pwm"] != pwm:
                if fila["t"] >= origen:
                    break
                anterior = None
                continue
            if fila["t"] >= origen and (fila["u"] != u or fila["w"] <= 0):
                break
            if not fila["nueva"]:
                continue
            instante = fila["t"] - origen
            if anterior is not None and fila["w"] > 0 and instante > -VENTANA_PREVIA_S:
                datos.append((anterior, instante, fila["w"]))
            anterior = instante

    if not datos:
        raise ValueError(f"{archivo}: no hay observaciones útiles del sensor")
    inicio, fin, velocidad = np.asarray(datos).T
    if np.count_nonzero(fin <= 0) < 2 or np.count_nonzero(inicio >= 0) < 4:
        raise ValueError(
            f"{archivo}: se requieren 2 intervalos completos antes y 4 después del escalón "
            f"(hay {np.count_nonzero(fin <= 0)} y {np.count_nonzero(inicio >= 0)})"
        )
    return inicio, fin, velocidad, u


def pwm_durante_frenado(archivo):
    """PWM del motor en el instante del escalón (0 = motor apagado)."""
    muestras, eventos = leer_ensayo(archivo)
    _, i0 = instante_escalon(muestras, eventos)
    return muestras[i0]["pwm"]


def escalon_promedio(inicio, fin, tau, retardo):
    """Promedia la respuesta unitaria en cada intervalo entre flancos."""
    a = np.maximum(inicio - retardo, 0)
    b = np.maximum(fin - retardo, 0)

    # Integra 1 - exp(-t/tau) desde el fin del retardo.
    integral = (b - a) + tau * np.exp(-a / tau) * np.expm1(-(b - a) / tau)
    return integral / (fin - inicio)


def ajustar(ensayos):
    """Estima K, tau y L comunes y una velocidad inicial por ejecución."""
    # Compensa la desaceleración libre con una pendiente local compartida.
    duracion = min(fin[-1] for _, fin, _, _ in ensayos)
    resolucion = float(np.median(np.concatenate([b - a for a, b, _, _ in ensayos])))
    medias = [(a + b) / 2 for a, b, _, _ in ensayos]

    def residuos(parametros):
        k, tau, retardo, pendiente, *bases = parametros
        return np.concatenate([
            base - pendiente * tiempo - k * u * escalon_promedio(a, b, tau, retardo) - w
            for (a, b, w, u), tiempo, base in zip(ensayos, medias, bases)
        ])

    # Acota el retardo a la ventana observada y prueba varias inicializaciones.
    retardos = (0, duracion / 5, duracion / 2)
    resultados = [
        least_squares(
            residuos,
            [5, duracion / 3, l, 0.1, *(w[0] for _, _, w, _ in ensayos)],
            bounds=([0, 1e-6, 0, 0, *([0] * len(ensayos))],
                    [np.inf, np.inf, duracion, np.inf, *([np.inf] * len(ensayos))]),
            x_scale="jac",
        )
        for l in retardos
    ]
    convergentes = [resultado for resultado in resultados if resultado.success]
    if not convergentes:
        raise ValueError("El ajuste no convergió con los datos disponibles")
    mejor = min(convergentes, key=lambda resultado: resultado.cost)
    k, tau, retardo, pendiente, *bases = map(float, mejor.x)
    normas = np.linalg.norm(mejor.jac, axis=0)
    jac = mejor.jac / np.where(normas > 0, normas, 1)
    condicion = float(np.linalg.cond(jac))
    if np.linalg.matrix_rank(jac) < len(mejor.x) or not np.isfinite(condicion) or condicion > 1e6:
        raise ValueError("Los ensayos no permiten separar ganancia, dinámica, retardo y deriva")

    # Las pérdidas por nivel sirven para revisar la zona muerta y la saturación.
    perdidas = {}
    for (a, b, w, u), tiempo, base in zip(ensayos, medias, bases):
        forma = escalon_promedio(a, b, tau, retardo)
        energia = np.dot(forma, forma)
        if energia == 0:
            raise ValueError("El retardo estimado deja un ensayo sin respuesta observable")
        perdida = float(np.dot(forma, base - pendiente * tiempo - w) / energia)
        perdidas.setdefault(u, []).append(perdida)

    return {
        "w_inicial_media_rad_s": float(np.mean(bases)),
        "K": k, "tau": tau, "tau_a": 0.0, "L": retardo,
        "polos_rad_s": [-1 / tau], "ceros_rad_s": [],
        "deriva_rad_s2": pendiente,
        "rmse_ajuste_rad_s": float(np.sqrt(np.mean(mejor.fun**2))),
        "condicion_jacobiano_escalado": condicion,
        "intervalos_completos": [dict(antes=int(np.count_nonzero(b<=0)), despues=int(np.count_nonzero(a>=0))) for a,b,_,_ in ensayos],
        "intervalo_mediano_sensor_s": resolucion,
        "niveles": [
            {"u": u, "perdida_estimada_rad_s": float(np.mean(perdidas[u]))}
            for u in sorted(perdidas)
        ],
    }


def cargar_ensayos(datos, grupo, velocidad):
    """Selecciona una sola carpeta de capturas y una velocidad inicial."""
    ensayos = []
    archivos = []
    raiz = (datos / grupo).resolve()
    with (datos / "condiciones_ensayos.csv").open(encoding="utf-8-sig", newline="") as entrada:
        for fila in csv.DictReader(entrada):
            relativa = Path(fila["archivo"])
            if not relativa.parts or relativa.parts[0] != grupo:
                continue
            if float(fila["w_objetivo_rpm"]) != velocidad:
                continue
            nivel = float(fila["u"])
            if nivel == 0:
                continue
            if int(fila['ppr']) != 8 or float(fila['ts_ms']) != 20:
                raise ValueError('La condicion requiere PPR8 y Ts20 ms')
            archivo = (datos / relativa).resolve()
            if not archivo.is_relative_to(raiz) or archivo in archivos:
                raise ValueError(f"Ruta fuera de {grupo} o duplicada: {relativa}")
            ensayos.append(preparar_ensayo(archivo, nivel))
            archivos.append(archivo)
    return ensayos, [archivo.relative_to(datos.resolve()).as_posix() for archivo in archivos]


def identificar(datos, velocidad):
    # Mantiene las capturas de validación fuera del ajuste.
    ensayos, archivos = cargar_ensayos(datos, "identificacion", velocidad)
    if len({ensayo[3] for ensayo in ensayos}) < 2:
        raise ValueError(f"Se requieren al menos dos niveles de frenado para {velocidad:g} rpm")
    pwms = {pwm_durante_frenado(datos / archivo) for archivo in archivos}
    if len(pwms) != 1:
        raise ValueError(f"Las capturas mezclan distintos PWM durante el frenado: {sorted(pwms)}")
    pwm = pwms.pop()

    modelo = ajustar(ensayos)
    modelo["condiciones"] = {
        "w_objetivo_rpm": velocidad,
        "u_min": min(ensayo[3] for ensayo in ensayos),
        "u_max": max(ensayo[3] for ensayo in ensayos),
        "archivos": archivos,
        "motor_durante_frenado": f"sostenido con PWM {pwm}" if pwm else "apagado",
        "pwm_durante_frenado": pwm,
        "ppr": 8, "ts_ms": 20,
        "w_inicial_media_rad_s": modelo.pop("w_inicial_media_rad_s"),
        "validado": False,
    }
    return modelo


def main():
    # La salida común permite cargar el resultado desde disenar_controlador.py.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--velocidad", type=float, required=True, help="consigna inicial en rpm")
    parser.add_argument("--datos", type=Path, default=AQUI.parents[1] / "datos")
    parser.add_argument("--salida", type=Path, default=AQUI / "modelo_planta.json")
    args = parser.parse_args()
    try:
        modelo = identificar(args.datos, args.velocidad)
        contenido = json.dumps(modelo, indent=2, allow_nan=False)
        with args.salida.open("x", encoding="utf-8") as salida:
            salida.write(contenido + "\n")
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"Modelo provisional guardado en {args.salida}")


if __name__ == "__main__":
    main()
