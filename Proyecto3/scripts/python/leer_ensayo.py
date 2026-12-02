"""Lectura y validación de ensayos del banco de frenado.

Acepta dos formatos:
  * Registro.h (8 columnas):  t_ms,modo,ref,w,e,u,pwm,nueva
  * Firmware V3.x (23 columnas, el que escribe Banco.h):
      t_ms,ref,w,e,u,rpm,pulsos,periodo_us,nuevo,edad_ms,valido,cota,pwm,
      servo_us,estado,modo,huecos,descartes,atraso_us,log_perdido,t_us,edad_us,ppr

Las dos devuelven las mismas claves (t_ms, t, modo, ref, w, e, u, pwm, nueva).
El formato del firmware agrega: t_pulso (instante de la última marca, en s),
periodo_s, estado y ppr. Los comentarios '#' se leen del CSV y, si existe, del
TXT de la misma captura (capturar_banco.py guarda los eventos solo ahí).
"""

import csv
import math
from pathlib import Path

ENCABEZADO = "t_ms,modo,ref,w,e,u,pwm,nueva".split(",")
ENCABEZADO_FIRMWARE = (
    "t_ms,ref,w,e,u,rpm,pulsos,periodo_us,nuevo,edad_ms,valido,cota,pwm,"
    "servo_us,estado,modo,huecos,descartes,atraso_us,log_perdido,t_us,edad_us,ppr"
).split(",")
ENCABEZADOS = (ENCABEZADO, ENCABEZADO_FIRMWARE)
MODOS_OA = {"OA", "PILOTO"}


def _flotante(texto):
    valor = float(texto)          # acepta "nan"
    return valor


def _fila_registro(fila):
    t_ms, modo, ref, w, error, u, pwm, nueva = fila
    muestra = dict(
        t_ms=int(t_ms), modo=modo, ref=float(ref), w=float(w), e=float(error),
        u=float(u), pwm=int(pwm), nueva=int(nueva),
    )
    muestra["t"] = muestra["t_ms"] / 1000
    if not all(map(math.isfinite, (muestra["ref"], muestra["w"], muestra["e"]))):
        raise ValueError("muestra fuera del formato")
    return muestra


def _fila_firmware(fila):
    d = dict(zip(ENCABEZADO_FIRMWARE, fila))
    modo = "OA" if d["modo"] in MODOS_OA else d["modo"]
    t_us, edad_us, periodo_us = int(d["t_us"]), int(d["edad_us"]), int(d["periodo_us"])
    w = _flotante(d["w"])
    # Una medición nueva y completa: marca recién llegada, periodo válido y sin cota.
    nueva = int(
        d["nuevo"] == "1" and d["valido"] == "1" and d["cota"] == "0"
        and periodo_us > 0 and math.isfinite(w)
    )
    return dict(
        t_ms=int(d["t_ms"]), modo=modo, ref=_flotante(d["ref"]), w=w, e=_flotante(d["e"]),
        u=float(d["u"]), pwm=int(d["pwm"]), nueva=nueva,
        t=t_us / 1e6, t_pulso=(t_us - edad_us) / 1e6, periodo_s=periodo_us / 1e6,
        estado=d["estado"], ppr=int(d["ppr"]), servo_us=int(d["servo_us"]),
    )


def leer_ensayo(archivo):
    """Devuelve (muestras, eventos) de una captura con un solo ensayo."""
    archivo = Path(archivo)
    muestras, eventos = [], []
    encabezado = None

    with archivo.open(encoding="utf-8-sig", newline="") as entrada:
        for numero, linea in enumerate(entrada, start=1):
            linea = linea.strip()
            if not linea:
                continue
            if linea.startswith("#"):
                eventos.append(linea)
                continue
            try:
                fila = next(csv.reader([linea], strict=True))
                if encabezado is None:
                    if fila not in ENCABEZADOS:
                        raise ValueError("encabezado incompatible (ni Registro.h ni firmware V3.x)")
                    encabezado = fila
                    continue
                if len(fila) != len(encabezado):
                    raise ValueError("número de columnas distinto al encabezado")
                muestra = _fila_registro(fila) if encabezado == ENCABEZADO else _fila_firmware(fila)

                # Un archivo = un ensayo: un solo modo y reloj que no retrocede.
                if muestra["modo"] not in ("OA", "PID") or muestra["t_ms"] < 0:
                    raise ValueError(f"modo no admitido: {muestra['modo']}")
                if muestras and (
                    muestra["modo"] != muestras[-1]["modo"] or muestra["t_ms"] < muestras[-1]["t_ms"]
                ):
                    raise ValueError("modo distinto o tiempo de ensayo fuera de orden")
                if not 0 <= muestra["u"] <= 1 or not 0 <= muestra["pwm"] <= 255:
                    raise ValueError("u o pwm fuera de rango")
                muestras.append(muestra)
            except (csv.Error, ValueError, KeyError) as exc:
                raise ValueError(f"{archivo}, línea {numero}: {exc}") from exc

    # Los eventos del TXT completan los del CSV (capturar_banco.py no los copia al CSV).
    txt = archivo.with_suffix(".txt")
    if txt.is_file():
        with txt.open(encoding="utf-8", errors="replace") as entrada:
            eventos += [l.strip() for l in entrada if l.startswith("#") and l.strip() not in eventos]

    if not muestras:
        raise ValueError(f"{archivo}: no contiene muestras de un ensayo")
    return muestras, eventos
