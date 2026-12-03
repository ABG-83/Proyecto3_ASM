"""Lectura y validación de ensayos del banco de frenado.

Acepta dos formatos:
  * Registro.h (8 columnas):  t_ms,modo,ref,w,e,u,pwm,nueva
  * Firmware V3.x (23 columnas, el que escribe Banco.h):
      t_ms,ref,w,e,u,rpm,pulsos,periodo_us,nuevo,edad_ms,valido,cota,pwm,
      servo_us,estado,modo,huecos,descartes,atraso_us,log_perdido,t_us,edad_us,ppr

Las dos devuelven las mismas claves (t_ms, t, modo, ref, w, e, u, pwm, nueva).
El formato del firmware agrega: t_pulso (instante de la última marca, en s),
periodo_s, estado y ppr. Los comentarios '#' se leen del CSV y, si existe, del
TXT de la misma captura para formatos históricos. En nuevas capturas marcadas
por capturar.py, los eventos del ensayo proceden exclusivamente del CSV.
"""

import csv
import math
import re
from pathlib import Path

ENCABEZADO = "t_ms,modo,ref,w,e,u,pwm,nueva".split(",")
ENCABEZADO_FIRMWARE = (
    "t_ms,ref,w,e,u,rpm,pulsos,periodo_us,nuevo,edad_ms,valido,cota,pwm,"
    "servo_us,estado,modo,huecos,descartes,atraso_us,log_perdido,t_us,edad_us,ppr"
).split(",")
ENCABEZADOS = (ENCABEZADO, ENCABEZADO_FIRMWARE)
MODOS_OA = {"OA", "PILOTO"}
ESTADOS = {"SETTLE", "KICK", "WARM", "FREE", "ACTIVE", "RELEASE", "IDLE"}
MODOS = {"OA", "PILOTO", "PID", "COAST", "TESTMOTOR", "TESTFRENO", "K", "NONE"}
MARCA_EVENTOS_CSV = '# CAPTURADOR eventos_del_ensayo_en_csv=1'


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
    if muestra['nueva'] not in (0,1) or not all(map(math.isfinite, (muestra["ref"], muestra["w"], muestra["e"], muestra['u']))):
        raise ValueError("muestra fuera del formato")
    return muestra


def _fila_firmware(fila):
    d = dict(zip(ENCABEZADO_FIRMWARE, fila))
    if d["estado"] not in ESTADOS or d["modo"] not in MODOS:
        raise ValueError("estado o modo desconocido")
    for clave in ("nuevo", "valido", "cota"):
        if d[clave] not in {"0", "1"}:
            raise ValueError(f"indicador invalido: {clave}")
    for clave in ("t_ms", "pulsos", "periodo_us", "huecos", "descartes", "atraso_us", "log_perdido", "t_us", "edad_us"):
        if int(d[clave]) < 0:
            raise ValueError(f"contador negativo: {clave}")
    if not 1 <= int(d["ppr"]) <= 20 or not (int(d["servo_us"]) == 0 or 1200 <= int(d["servo_us"]) <= 1800):
        raise ValueError("ppr o servo fuera de rango")
    if int(d["edad_ms"]) < -1:
        raise ValueError("edad negativa fuera del centinela -1")
    modo = "OA" if d["modo"] in MODOS_OA else d["modo"]
    t_us, edad_us, periodo_us = int(d["t_us"]), int(d["edad_us"]), int(d["periodo_us"])
    w = _flotante(d["w"])
    if not all(math.isfinite(float(d[k])) for k in ("ref", "u")):
        raise ValueError("referencia o accion no finita")
    error,rpm=float(d["e"]),float(d["rpm"])
    if any(math.isinf(v) for v in (w,error,rpm)):
        raise ValueError("medicion infinita")
    if d["valido"] == "1" and (not all(math.isfinite(v) for v in (w,error,rpm)) or w <= 0 or periodo_us <= 0):
        raise ValueError("medicion marcada valida sin periodo/velocidad")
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
        pulsos=int(d["pulsos"]), huecos=int(d["huecos"]), descartes=int(d["descartes"]),
        atraso_us=int(d["atraso_us"]), log_perdido=int(d["log_perdido"]),
        valido=int(d["valido"]), cota=int(d["cota"]),
    )


def reconocer_firmware(fila):
    """Solo recupera el esquema de 23 columnas si todos sus tipos son validos."""
    if len(fila) != len(ENCABEZADO_FIRMWARE):
        return False
    try:
        m = _fila_firmware(fila)
        return m["t_ms"] >= 0 and 0 <= m["u"] <= 1 and 0 <= m["pwm"] <= 255
    except (ValueError, KeyError, OverflowError):
        return False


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
                    if fila in ENCABEZADOS:
                        encabezado = fila
                        continue
                    if reconocer_firmware(fila):
                        encabezado = ENCABEZADO_FIRMWARE
                        eventos.append("# ENCABEZADO_RECUPERADO esquema=23; verificar inicio y fin")
                    else:
                        raise ValueError("encabezado incompatible (ni Registro.h ni firmware V3.x)")
                if len(fila) != len(encabezado):
                    raise ValueError("número de columnas distinto al encabezado")
                muestra = _fila_registro(fila) if encabezado == ENCABEZADO else _fila_firmware(fila)

                # Un archivo = un ensayo: un solo modo y reloj que no retrocede.
                if muestra["modo"] not in MODOS or muestra["t_ms"] < 0:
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

    # Compatibilidad con capturadores históricos que guardaban eventos solo en TXT.
    txt = archivo.with_suffix(".txt")
    if txt.is_file():
        with txt.open(encoding="utf-8", errors="replace") as entrada:
            lineas = entrada.readlines()
        # Nuevas capturas: TXT es diagnóstico íntegro, también fuera del ensayo.
        # Los archivos históricos sin esta marca conservan su lectura original.
        if not any(l.strip() == MARCA_EVENTOS_CSV for l in lineas):
            eventos += [l.strip() for l in lineas if l.startswith("#") and l.strip() not in eventos]

    if not muestras:
        raise ValueError(f"{archivo}: no contiene muestras de un ensayo")
    return muestras, eventos


def validar_integridad(muestras, eventos):
    """Lectura historica permisiva; uso en identificacion deliberadamente estricto."""
    for patron, nombre in ((r"^# INICIO\b", "inicio"), (r"^# FIN\b", "finalizacion")):
        if sum(bool(re.search(patron, e)) for e in eventos) != 1:
            raise ValueError(f"captura incompleta o multiple: evento de {nombre}")
    if any('secuencias=1' in e for e in eventos if e.startswith('# INICIO ')):
        seq=[int(m.group(1)) for e in eventos if (m:=re.search(r'^# FILA seq=(\d+)$',e))]
        finales=[int(m.group(1)) for e in eventos if e.startswith('# FIN ') and (m:=re.search(r'\bfilas=(\d+)',e))]
        if seq!=list(range(1,len(muestras)+1)) or finales!=[len(muestras)]:
            raise ValueError('perdida o desorden de filas del registro por secuencia')
    for e in eventos:
        if re.search(r"# (PARADA:|ERROR_|LOG_USB_PERDIDO|FILA_INVALIDA|CAPTURA_INCOMPLETA)", e):
            raise ValueError(f"captura con fallo: {e}")
        if "# DETENIDO:" in e and "DETENIDO:TIEMPO_FRENO" not in e:
            raise ValueError(f"captura abortada: {e}")
        if re.search(r"\bperdidas=[1-9]\d*", e):
            raise ValueError("captura con perdidas del registro")
    if "estado" not in muestras[0]:
        return
    anterior = None
    for m in muestras:
        if any(m[k] for k in ("huecos", "descartes", "log_perdido")) or m["atraso_us"] > 100000:
            raise ValueError("captura con huecos, descartes, perdidas o atraso")
        if anterior:
            if m["t"] <= anterior["t"] or m["ppr"] != anterior["ppr"]:
                raise ValueError("reloj o PPR inconsistente")
            diff = m["pulsos"] - anterior["pulsos"]
            if diff < 0 or diff > 1:
                raise ValueError("pulsos no registrados o contador fuera de orden")
            if m["t"]-anterior["t"] > .25:
                raise ValueError("hueco temporal del registro mayor de 250 ms")
        anterior=m
    if muestras[0]["estado"] != "SETTLE" or muestras[-1]["estado"] != "RELEASE":
        raise ValueError("captura incompleta: faltan preparacion o liberacion")
