"""Interactive serial CSV recorder. Never starts motion on its own."""
import argparse
import csv
import datetime
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import queue
import re
import threading
import time

from leer_ensayo import (ENCABEZADOS, ENCABEZADO_FIRMWARE, MODOS,
                         reconocer_firmware, _fila_registro, MARCA_EVENTOS_CSV)


class EstadoSesion(Enum):
    ESPERA = 'espera'
    ACTIVA = 'captura activa'
    FINALIZADA = 'ensayo finalizado'


class EnsayoAdicional(ValueError):
    """A second start after FIN must not invalidate the already complete CSV."""


ORDENES_INICIO = {'PILOTO', 'OA', 'PID', 'TESTMOTOR', 'TESTFRENO', 'COAST', 'K'}


def permitir_orden(orden, sesion):
    """Block a second physical start BEFORE sending it, retaining one trial/file."""
    return not (orden.strip().upper() in ORDENES_INICIO and
                (sesion.estado != EstadoSesion.ESPERA or sesion.arranque_enviado))


@dataclass
class SesionCaptura:
    estado: EstadoSesion = EstadoSesion.ESPERA
    modo: str | None = None
    encabezado: list | None = None
    secuencia_pendiente: str | None = None
    arranque_enviado: bool = False

    def volcar_secuencia(self, salida):
        if self.secuencia_pendiente is not None:
            salida.write(self.secuencia_pendiente + '\n')
            self.secuencia_pendiente = None


def _modo_evento(linea):
    modos = re.findall(r'\bmodo=([^\s;]+)', linea)
    return modos[0] if len(modos) == 1 else None


def guardar_linea(linea, salida, sesion):
    """Filtra un flujo ya conservado en TXT; un INICIO real abre el único ensayo.

    Devuelve la sesión, que debe reutilizarse para todas las líneas del archivo.
    El encabezado solo se recupera con una fila válida del modo del INICIO.
    """
    if sesion is None:
        sesion = SesionCaptura()
    if not linea:
        return sesion
    if linea.startswith('# INICIO '):
        modo = _modo_evento(linea)
        if modo == 'NONE':
            return sesion
        if modo not in MODOS:
            if sesion.estado == EstadoSesion.ACTIVA:
                raise ValueError('INICIO ambiguo dentro del ensayo.')
            return sesion
        if sesion.estado != EstadoSesion.ESPERA:
            if sesion.estado == EstadoSesion.FINALIZADA:
                raise EnsayoAdicional('Usa un archivo distinto para cada ensayo.')
            raise ValueError('Usa un archivo distinto para cada ensayo.')
        sesion.modo = modo
        sesion.estado = EstadoSesion.ACTIVA
        salida.write(linea + '\n')
        return sesion
    if sesion.estado != EstadoSesion.ACTIVA:
        return sesion
    if linea.startswith('# FIN '):
        modo = _modo_evento(linea)
        if modo == 'NONE':
            return sesion
        if modo != sesion.modo:
            raise ValueError('FIN no corresponde al modo del INICIO.')
        sesion.volcar_secuencia(salida)
        salida.write(linea + '\n')
        sesion.estado = EstadoSesion.FINALIZADA
        return sesion
    if linea.startswith('# FILA '):
        sesion.volcar_secuencia(salida)
        sesion.secuencia_pendiente = linea
        return sesion
    if linea.startswith('t_ms,'):
        encabezado = next(csv.reader([linea], strict=True))
        if encabezado not in ENCABEZADOS:
            raise ValueError('El encabezado CSV no coincide con Registro.h ni con el firmware V3.x.')
        if sesion.encabezado is not None and encabezado != sesion.encabezado:
            raise ValueError('Usa un archivo distinto para cada ensayo.')
        if sesion.encabezado is None:
            csv.writer(salida).writerow(encabezado)
            sesion.encabezado = encabezado
    elif linea.startswith('#'):
        salida.write(linea + '\n')
    elif ',' in linea or linea[0].isdigit():
        # Un registro incompleto queda en el TXT y se avisa en consola.
        try:
            fila = next(csv.reader([linea], strict=True))
        except csv.Error:
            fila = []
        modo = fila[15] if len(fila) == 23 else fila[1] if len(fila) == 8 else None
        if modo == 'NONE':
            sesion.secuencia_pendiente = None
            return sesion
        if modo is not None and modo != sesion.modo:
            raise ValueError('Modo distinto al INICIO; usa un archivo distinto para cada ensayo.')
        sesion.volcar_secuencia(salida)
        if sesion.encabezado is None and reconocer_firmware(fila):
            sesion.encabezado = ENCABEZADO_FIRMWARE
            salida.write('# ENCABEZADO_RECUPERADO esquema=23; verificar inicio y fin\n')
            csv.writer(salida).writerow(sesion.encabezado)
        valida = False
        if sesion.encabezado == ENCABEZADO_FIRMWARE:
            valida = reconocer_firmware(fila)
        elif sesion.encabezado and len(fila) == len(sesion.encabezado):
            try:
                _fila_registro(fila)
                valida = True
            except ValueError:
                pass
        if valida:
            csv.writer(salida).writerow(fila)
        else:
            salida.write('# FILA_INVALIDA ' + linea + '\n')
            print('Fila CSV incompleta o inválida. Consulta el registro TXT.')
    return sesion


def main():
    import serial
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',default='COM4')
    parser.add_argument('--salida',type=Path,default=Path('ensayo_OA.csv'))
    args=parser.parse_args()
    if args.salida.exists() or args.salida.with_suffix('.txt').exists():
        raise SystemExit('Ya existe el registro. Usa otro nombre para conservarlo.')
    pending=queue.Queue()
    def keyboard():
        while True:
            try: value=input()
            except EOFError: value='SALIR'
            pending.put(value)
            if value.strip().upper()=='SALIR':return
    # Set control lines BEFORE opening; do not deliberately reset the board.
    port=serial.Serial();port.port=args.port;port.baudrate=115200;port.timeout=.1
    port.dtr=False;port.rts=False
    with port, args.salida.open('x',newline='',encoding='utf-8') as out, args.salida.with_suffix('.txt').open('x',encoding='utf-8') as raw:
        sesion = SesionCaptura()
        fragmentos = bytearray()
        fallo = False
        raw.write('# Captura '+datetime.datetime.now().isoformat()+'\n')
        raw.write(MARCA_EVENTOS_CSV + '\n')
        raw.flush()
        print('Conectado. H ayuda, ? estado. Cada orden con Enter. SALIR termina captura.')
        threading.Thread(target=keyboard,daemon=True).start()
        try:
            while True:
                while not pending.empty():
                    cmd=pending.get()
                    if cmd.strip().upper()=='SALIR':return
                    if not permitir_orden(cmd, sesion):
                        print('Arranque no enviado: un ensayo por archivo. SALIR y abre otro nombre de captura.')
                        raw.write('# ORDEN_RECHAZADA archivo_unico '+cmd+'\n');raw.flush()
                        continue
                    port.write((cmd+'\n').encode('ascii',errors='strict'))
                    if cmd.strip().upper() in ORDENES_INICIO:sesion.arranque_enviado=True
                    raw.write('# ENVIADO '+cmd+'\n');raw.flush()
                # Una lectura con timeout puede terminar en mitad de una fila.
                fragmento = port.readline()
                fragmentos.extend(fragmento)
                if len(fragmentos) > 4096:
                    raise ValueError('Trama sin fin de linea mayor de 4096 bytes')
                if not fragmento.endswith(b'\n'):
                    continue
                line = fragmentos.decode('utf-8', errors='replace').strip()
                fragmentos.clear()
                if not line:continue
                print(line);raw.write(line+'\n');raw.flush()
                if sesion.estado == EstadoSesion.ESPERA and line.startswith(('# BLOQUEADO:', '# PID_BLOQUEADO:', '# SOSTEN_BLOQUEADO:', '# PID_SOSTENIDO_BLOQUEADO:')):
                    sesion.arranque_enviado=False  # firmware explicitly rejected, no trial began
                guardar_linea(line, out, sesion)
                out.flush()
        except EnsayoAdicional:
            # Raw already contains the extra INICIO. Preserve the first complete
            # trial, close normally, and stop any externally started second run.
            print('Se recibio otro INICIO tras FIN. Primer ensayo conservado; usa otro archivo. Se enviara S.')
        except Exception:
            fallo = True
            raise
        finally:
            sesion.volcar_secuencia(out)
            if fragmentos:
                raw.write(fragmentos.decode('utf-8', errors='replace'))
            if sesion.estado != EstadoSesion.FINALIZADA or fragmentos or fallo:
                out.write('# CAPTURA_INCOMPLETA sesion sin finalizar, trama parcial o error de captura\n')
                raw.write('\n# CAPTURA_INCOMPLETA\n')
            # An explicit stop on exit; never auto-start the bench.
            port.write(b'S\n');port.flush();time.sleep(.1)
            print('Se envio S; desconecta las fuentes al terminar.')

if __name__=='__main__':main()
