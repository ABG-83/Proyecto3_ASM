"""Utilidades comunes (V4.0) para analizar capturas del banco de frenado.

- marcas(): un registro por marca nueva (instante, periodo, indice de marca, servo, estado).
- geometria(): fraccion de vuelta de cada una de las 8 marcas, medida en marcha estable.
  Las marcas no estan igual espaciadas (+-15 %); sin corregir, la velocidad "por marca"
  tiene un ruido de ~+-6,5 rpm aunque la rueda gire a velocidad constante.
- rpm_corregida(): velocidad por intervalo corregida con esa geometria.
- rpm_por_vuelta(): promedio movil centrado de 8 intervalos (una vuelta exacta).
- eventos(): lineas '# ...' del CSV y de su TXT hermano, sin duplicados.
- configuracion(): rampa, WMIN, MPWM, U y ganancias registradas por el firmware.

Solo lee archivos; no abre puertos ni mueve el banco.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from leer_ensayo import leer_ensayo

MARCAS = 8
CLAVE = re.compile(r'(\w+)=([-+]?[0-9.]+(?:[eE][-+]?\d+)?|nan|NAN)')


@dataclass
class Marca:
    t: float          # instante de la marca [s desde el inicio del ensayo]
    periodo: float    # intervalo desde la marca anterior [s]
    indice: int       # contador de pulsos (identifica la marca fisica con indice % 8)
    servo: int
    estado: str
    u: float


def marcas(archivo) -> list[Marca]:
    filas, _ = leer_ensayo(archivo)
    out = []
    for f in filas:
        if f.get('nueva') and f.get('periodo_s'):
            out.append(Marca(f['t_pulso'], f['periodo_s'], int(f['pulsos']), int(f['servo_us']), f['estado'], float(f['u'])))
    # una marca puede aparecer en dos filas (fila periodica y fila de evento): conservar la primera
    vistos, unicas = set(), []
    for m in out:
        if m.indice not in vistos:
            vistos.add(m.indice); unicas.append(m)
    return unicas


def eventos(archivo) -> list[str]:
    archivo = Path(archivo)
    vistos, lineas = set(), []
    for p in (archivo, archivo.with_suffix('.txt')):
        if not p.exists():
            continue
        for l in p.read_text(encoding='utf-8', errors='replace').splitlines():
            l = l.strip()
            if l.startswith('#') and not l.startswith('# FILA') and l not in vistos:
                vistos.add(l); lineas.append(l)
    return lineas


def campos(linea: str) -> dict:
    out = {}
    for k, v in CLAVE.findall(linea):
        try:
            out[k] = float(v)
        except ValueError:
            out[k] = float('nan')
    return out


def evento(archivo, prefijo: str):
    for l in eventos(archivo):
        if l.startswith(prefijo):
            return l
    return None


def configuracion(archivo) -> dict:
    """Parametros registrados por el firmware para este ensayo."""
    cfg = {}
    for l in eventos(archivo):
        if l.startswith('# V3.6_SOSTEN activo='):
            c = campos(l); cfg.update(rampa_s=c.get('rampa_s'), wmin_rpm=c.get('wmin_rpm'), mpwm=c.get('pwm_sostenido'))
        elif l.startswith('# RPM_INICIAL='):
            cfg['rpm_inicial'] = float(l.split('=')[1].split()[0])
            cfg['modo'] = l.split('modo=')[1].split()[0]
        elif l.startswith('# ESCALON '):
            c = campos(l); cfg.update(t_escalon=c['t_us']/1e6, u_oa=c['u'], servo_oa=c['servo_us'])
        elif l.startswith('# PID_SOSTENIDO_INICIO '):
            c = campos(l); cfg.update(t_pid=c['t_us']/1e6, w0=c['w0'], wmin=c['wmin'], kp=c['kp'], ki=c['ki'], kd=c['kd'],
                                      umax=c.get('umax'), uff=c.get('uff'))
        elif l.startswith('# PID_METRICAS '):
            cfg['metricas'] = campos(l)
        elif l.startswith('# V4.0_EXTRAS '):
            cfg['extras'] = campos(l)
        elif l.startswith('# EXTRAS_FIN '):
            cfg['extras_fin'] = campos(l)
        elif l.startswith('# DETENIDO:'):
            cfg['fin'] = l.split(':', 1)[1].strip()
        elif l.startswith('# PARADA:'):
            cfg['fin'] = 'PARADA_' + l.split(':', 1)[1].split(';')[0].strip()
    cfg['t_freno'] = cfg.get('t_pid', cfg.get('t_escalon'))
    cfg['antibloqueo_n'] = sum(1 for l in eventos(archivo) if l.startswith('# ANTIBLOQUEO_LIBERA'))
    return cfg


def geometria(ms: list[Marca], hasta: float | None = None) -> np.ndarray | None:
    """Fraccion de vuelta de cada marca (indice % 8), promediando vueltas completas consecutivas
    antes de 'hasta' (normalmente el inicio del frenado). Devuelve None si no hay 2 vueltas."""
    sel = [m for m in ms if m.estado == 'WARM' and (hasta is None or m.t < hasta)]
    fr = [[] for _ in range(MARCAS)]
    for i in range(len(sel) - MARCAS + 1):
        v = sel[i:i + MARCAS]
        if v[-1].indice - v[0].indice != MARCAS - 1:
            continue
        T = sum(m.periodo for m in v)
        for m in v:
            fr[m.indice % MARCAS].append(m.periodo / T)
    if min(len(x) for x in fr) < 2:
        return None
    g = np.array([np.mean(x) for x in fr])
    return g / g.sum()


def rpm_corregida(ms: list[Marca], g: np.ndarray | None):
    """(t_medio, rpm) por intervalo; con geometria, cada intervalo cubre g[j] de vuelta."""
    t = np.array([m.t - m.periodo / 2 for m in ms])
    if g is None:
        return t, np.array([60 / (MARCAS * m.periodo) for m in ms])
    return t, np.array([60 * g[m.indice % MARCAS] / m.periodo for m in ms])


def rpm_por_vuelta(ms: list[Marca]):
    """Promedio centrado de 8 intervalos consecutivos (una vuelta exacta)."""
    t, v = [], []
    for i in range(4, len(ms) - 4):
        w = ms[i - 4:i + 4]
        if w[-1].indice - w[0].indice != MARCAS - 1:
            continue
        T = sum(m.periodo for m in w)
        t.append(w[0].t - w[0].periodo + T / 2); v.append(60 / T)
    return np.array(t), np.array(v)


def rampa(w0_rpm: float, wmin_rpm: float, rampa_s: float):
    def ref(t):
        t = np.asarray(t, dtype=float)
        return np.where(t <= 0, w0_rpm, np.maximum(wmin_rpm, w0_rpm - (w0_rpm - wmin_rpm) * t / rampa_s))
    return ref


def pid_ciclos(archivo):
    """Lineas PID_CICLO como arreglos (t [s desde el inicio], ref [rpm], w_usada [rpm], u)."""
    t, r, w, u = [], [], [], []
    vistos = set()
    for l in eventos(archivo):
        if l.startswith('# PID_CICLO '):
            c = campos(l)
            if c['t_us'] in vistos:
                continue
            vistos.add(c['t_us'])
            t.append(c['t_us'] / 1e6); r.append(c['ref'] * 60 / (2 * math.pi)); w.append(c['w_usada'] * 60 / (2 * math.pi)); u.append(c['u'])
    o = np.argsort(t)
    return np.array(t)[o], np.array(r)[o], np.array(w)[o], np.array(u)[o]
