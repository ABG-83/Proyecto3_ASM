"""Captura en lote (V4.0): corre un PLAN de ensayos y guarda un CSV/TXT por corrida.

Uso:
    python capturar_lote.py --port COM3 --plan plan.txt --carpeta datos/finales
    python capturar_lote.py --plan plan.txt --solo-revisar        (muestra el plan sin abrir el puerto)

Formato del plan (una corrida por linea; '#' comenta):
    COMUN: PPR8 LIBRE0 FRENO3000 SOSTEN1 PIDEXP1 KD0 MPWM110 RAMPA2.5 WMIN40
    oa_u027_abs0 x3: U0.27 ABS0 -> OA
    pid_d4 x3: UMAX0.3 KP0.015 KI0.12 UFF0.1 -> PID
'COMUN' aplica a las lineas siguientes hasta el proximo COMUN. 'xN' = repeticiones.

Seguridad (igual que capturar.py, pero por corrida):
  - Antes de CADA corrida pide Enter (o 's' para saltar, 'q' para terminar). Con
    --sin-confirmar no pregunta; usarlo solo con el banco protegido y alguien mirando.
  - Si el firmware rechaza una orden de configuracion (INVALIDO/BLOQUEADO), esa corrida
    NO arranca.
  - Una corrida por archivo; nunca sobrescribe (si existe, usa la siguiente repeticion).
  - Ctrl+C envia X (parada de emergencia) y termina.
"""
from __future__ import annotations

import argparse
import datetime
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from capturar import EnsayoAdicional, EstadoSesion, ORDENES_INICIO, SesionCaptura, guardar_linea
from leer_ensayo import MARCA_EVENTOS_CSV

RECHAZO = re.compile(r'^# (\w+_INVALIDO|BLOQUEADO|\w+_BLOQUEADO|EXTRA_BLOQUEADO|OCUPADO|LIMITE_CALIBRACION)')


@dataclass
class Corrida:
    nombre: str
    repeticiones: int
    comun: list
    ordenes: list
    arranque: str


def leer_plan(texto: str) -> list[Corrida]:
    comun, plan = [], []
    for n, linea in enumerate(texto.splitlines(), 1):
        linea = linea.split('#', 1)[0].strip()
        if not linea:
            continue
        if linea.upper().startswith('COMUN:'):
            comun = linea.split(':', 1)[1].split()
            continue
        m = re.fullmatch(r'([\w.\-]+)(?:\s+x(\d+))?\s*:\s*(.*?)\s*->\s*(\w+)', linea)
        if not m:
            raise ValueError(f'plan, linea {n}: formato "nombre xN: ORDENES -> ARRANQUE"')
        nombre, rep, ordenes, arranque = m.group(1), int(m.group(2) or 1), m.group(3).split(), m.group(4).upper()
        if arranque not in ORDENES_INICIO:
            raise ValueError(f'plan, linea {n}: arranque {arranque} no es {sorted(ORDENES_INICIO)}')
        if any(o.upper() in ORDENES_INICIO for o in comun + ordenes):
            raise ValueError(f'plan, linea {n}: las ordenes de configuracion no pueden arrancar el banco')
        if rep < 1 or rep > 10:
            raise ValueError(f'plan, linea {n}: repeticiones 1..10')
        plan.append(Corrida(nombre, rep, list(comun), ordenes, arranque))
    if not plan:
        raise ValueError('plan vacio')
    return plan


class Puerto:
    """Envuelve el puerto serie: lineas completas, con registro TXT de todo lo recibido."""

    def __init__(self, port, reloj=time.monotonic):
        self.port = port; self.buf = bytearray(); self.reloj = reloj

    def enviar(self, orden):
        self.port.write((orden + '\n').encode('ascii', errors='strict'))

    def linea(self):
        frag = self.port.readline()
        self.buf.extend(frag)
        if len(self.buf) > 4096:
            raise ValueError('Trama sin fin de linea mayor de 4096 bytes')
        if not frag.endswith(b'\n'):
            return None
        l = self.buf.decode('utf-8', errors='replace').strip(); self.buf.clear()
        return l


def drenar(p: Puerto, raw, segundos, hasta=None):
    """Lee lineas durante 'segundos' (o hasta ver 'hasta'); las guarda en raw y las devuelve."""
    fin = p.reloj() + segundos; vistas = []
    while p.reloj() < fin:
        l = p.linea()
        if l is None:
            continue
        if l:
            raw.write(l + '\n'); vistas.append(l)
            if hasta and l.startswith(hasta):
                break
    raw.flush()
    return vistas


def correr(p: Puerto, c: Corrida, csv_path: Path, timeout=30.0, pausa_orden=.15):
    """Una corrida completa. Devuelve (estado, motivo)."""
    with csv_path.open('x', newline='', encoding='utf-8') as out, csv_path.with_suffix('.txt').open('x', encoding='utf-8') as raw:
        raw.write('# Captura ' + datetime.datetime.now().isoformat() + ' (capturar_lote.py)\n')
        raw.write(MARCA_EVENTOS_CSV + '\n')
        raw.write(f'# LOTE corrida={csv_path.stem} ordenes={" ".join(c.comun + c.ordenes)} arranque={c.arranque}\n')
        for o in c.comun + c.ordenes:
            p.enviar(o); raw.write('# ENVIADO ' + o + '\n')
            for l in drenar(p, raw, pausa_orden):
                if RECHAZO.match(l):
                    raw.write('# LOTE_CANCELADA orden rechazada por el firmware: ' + o + '\n')
                    out.write('# CAPTURA_INCOMPLETA orden rechazada: ' + o + '\n')
                    return 'rechazada', f'{o}: {l}'
        p.enviar('?'); raw.write('# ENVIADO ?\n'); drenar(p, raw, pausa_orden)
        sesion = SesionCaptura()
        p.enviar(c.arranque); raw.write('# ENVIADO ' + c.arranque + '\n'); sesion.arranque_enviado = True
        fin = p.reloj() + timeout
        try:
            while p.reloj() < fin and sesion.estado != EstadoSesion.FINALIZADA:
                l = p.linea()
                if not l:
                    continue
                raw.write(l + '\n')
                if sesion.estado == EstadoSesion.ESPERA and RECHAZO.match(l):
                    out.write('# CAPTURA_INCOMPLETA arranque rechazado\n')
                    return 'rechazada', l
                guardar_linea(l, out, sesion)
        except EnsayoAdicional:
            pass
        finally:
            sesion.volcar_secuencia(out); out.flush(); raw.flush()
        if sesion.estado != EstadoSesion.FINALIZADA:
            p.enviar('S'); raw.write('# ENVIADO S (timeout del lote)\n')
            out.write('# CAPTURA_INCOMPLETA timeout del lote\n')
            return 'incompleta', 'sin FIN dentro del tiempo limite'
        return 'ok', ''


def siguiente_archivo(carpeta: Path, nombre: str, r: int) -> Path:
    while (carpeta / f'{nombre}_r{r}.csv').exists() or (carpeta / f'{nombre}_r{r}.txt').exists():
        r += 1
    return carpeta / f'{nombre}_r{r}.csv'


def ejecutar(plan, puerto, carpeta: Path, confirmar=input, sin_confirmar=False, pausa=3.0, timeout=30.0, reloj=time.monotonic):
    carpeta.mkdir(parents=True, exist_ok=True)
    p = Puerto(puerto, reloj); resultados = []
    for c in plan:
        for r in range(1, c.repeticiones + 1):
            destino = siguiente_archivo(carpeta, c.nombre, r)
            if not sin_confirmar:
                resp = confirmar(f'[{destino.name}] {c.arranque} con {" ".join(c.ordenes)}  -> Enter corre, s salta, q termina: ').strip().lower()
                if resp == 'q':
                    return resultados
                if resp == 's':
                    resultados.append((destino.name, 'saltada', '')); continue
            estado, motivo = correr(p, c, destino, timeout=timeout)
            resultados.append((destino.name, estado, motivo))
            print(f'{destino.name}: {estado} {motivo}')
            if pausa:
                time.sleep(pausa)
    return resultados


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--plan', required=True, type=Path)
    ap.add_argument('--port', default='COM3')
    ap.add_argument('--carpeta', type=Path, default=Path('datos/finales'))
    ap.add_argument('--sin-confirmar', action='store_true')
    ap.add_argument('--solo-revisar', action='store_true')
    ap.add_argument('--pausa', type=float, default=3.0, help='segundos entre corridas (rueda detenida)')
    a = ap.parse_args(argv)
    plan = leer_plan(a.plan.read_text(encoding='utf-8'))
    total = sum(c.repeticiones for c in plan)
    for c in plan:
        print(f'{c.nombre} x{c.repeticiones}: {" ".join(c.comun + c.ordenes)} -> {c.arranque}')
    print(f'Total: {total} corridas')
    if a.solo_revisar:
        return 0
    import serial
    port = serial.Serial(); port.port = a.port; port.baudrate = 115200; port.timeout = .1
    port.dtr = False; port.rts = False                     # no reiniciar la placa al abrir
    with port:
        try:
            res = ejecutar(plan, port, a.carpeta, sin_confirmar=a.sin_confirmar, pausa=a.pausa)
        except KeyboardInterrupt:
            port.write(b'X\n'); port.flush(); time.sleep(.1)
            print('\nInterrumpido: se envio X (parada de emergencia).')
            return 1
        port.write(b'S\n'); port.flush()
    ok = sum(1 for _, e, _ in res if e == 'ok')
    print(f'\n{ok}/{len(res)} corridas completas. Revisar con analizar_pid_exp.py o comparar_finales.py')
    return 0


if __name__ == '__main__':
    sys.exit(main())
