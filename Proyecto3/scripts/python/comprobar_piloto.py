"""Comprueba un unico piloto real CSV+TXT; no genera ni rellena medidas."""
import argparse
import csv
import json
import re
from pathlib import Path


def comprobar(csv_path, minimo=3):
    csv_path = Path(csv_path)
    with csv_path.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError('El CSV esta vacio: todavia no hay un ensayo capturado.')
    required = {'t_us', 'edad_us', 'ppr', 'pwm', 'u', 'estado', 'modo',
                'nuevo', 'valido', 'cota', 'pulsos', 'periodo_us',
                'huecos', 'descartes', 'log_perdido'}
    if not required.issubset(rows[0]):
        raise ValueError('Se necesita el CSV de Banco_Piloto con t_us, edad_us y ppr. El OA anterior no sirve para este protocolo.')
    if any(r['modo'] != 'PILOTO' for r in rows):
        raise ValueError('El archivo mezcla modos o contiene un ensayo distinto de PILOTO.')
    times = [int(r['t_us']) for r in rows]
    if any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError('El tiempo se reinicia o se repite: guardar un solo ensayo por archivo.')
    raw_path = csv_path.with_suffix('.txt')
    raw = raw_path.read_text(encoding='utf-8-sig')
    events = re.findall(r'^# PILOTO_EVENT t_us=(\d+) estado=(\w+) pwm=(\d+) u=([\d.]+)$', raw, re.M)
    def event(name):
        found = [e for e in events if e[1] == name]
        if len(found) != 1:
            raise ValueError(f'Falta un evento unico {name}; el piloto no completo el protocolo.')
        return int(found[0][0])
    applied, released = (event(s) for s in ('ACTIVE', 'RELEASE'))
    immediate = bool(re.search(r'^# INMEDIATO prepos_us=', raw, re.M))
    if immediate:
        cuts = re.findall(r'^# CORTE_MOTOR t_us=(\d+) pwm=0$', raw, re.M)
        if len(cuts) != 1 or any(e[1] == 'FREE' for e in events):
            raise ValueError('Corte inmediato ausente, duplicado o mezcla con FREE.')
        cut = int(cuts[0])
    else:
        cut = event('FREE')
    if not (cut <= applied < released and (immediate or cut < applied)):
        raise ValueError('El orden de corte, aplicacion y liberacion no es valido.')
    after_cut = [r for r in rows if int(r['t_us']) >= cut]
    if any(int(r['pwm']) != 0 for r in after_cut):
        raise ValueError('El motor volvio a encenderse despues del corte; descartar este ensayo.')
    free = [r for r in after_cut if r['estado'] == 'FREE']
    active = [r for r in after_cut if r['estado'] == 'ACTIVE']
    if any(float(r['u']) != 0 for r in free):
        raise ValueError('El freno no permanecio libre durante FREE.')
    levels = {float(r['u']) for r in active}
    if len(levels) != 1 or next(iter(levels)) <= 0:
        raise ValueError('El nivel de freno no fue fijo y positivo.')
    if len({int(r['ppr']) for r in rows}) != 1:
        raise ValueError('PPR cambio durante el ensayo.')
    valid = {'libre': [], 'freno': []}
    crossing, jumped = 0, 0
    previous = None
    for r in rows:
        count = int(r['pulsos'])
        if r['nuevo'] != '1':
            continue
        delta = count - previous if previous is not None else None
        previous = count
        if delta != 1:
            if int(r['t_us']) >= cut:
                jumped += 1
            continue
        if r['valido'] != '1' or r['cota'] != '0':
            continue
        period, ppr = int(r['periodo_us']), int(r['ppr'])
        if period <= 0 or ppr <= 0:
            continue
        end = int(r['t_us']) - int(r['edad_us'])
        start = end - period
        # Open boundaries discard pulses coincident with a command event.
        # A period spanning the cut or the brake command is never a full-phase observation.
        phase = ('libre' if cut < start and end < applied else
                 'freno' if applied < start and end < released else None)
        if phase:
            valid[phase].append({'pulso': count, 'inicio_us': start, 'fin_us': end,
                                 'rpm': 60_000_000 / (ppr * period)})
        elif end >= cut and start <= released:
            crossing += 1
    issues = []
    if "# AVISO: cabecera no recibida" in raw:
        issues.append("Cabecera recuperada: verificar integridad del registro.")
    for key in ('huecos', 'descartes', 'log_perdido'):
        before = next((r for r in reversed(rows) if int(r['t_us']) <= cut), None)
        if before is None:
            issues.append('No hay fila anterior al corte para verificar ' + key)
            continue
        baseline = int(before[key])
        if any(int(r[key]) > baseline for r in after_cut):
            issues.append(f'Aumento {key} durante la medicion.')
    if jumped:
        issues.append(f'{jumped} saltos de contador sin todos los periodos registrados.')
    if '# FIN modo=PILOTO' not in raw or '# DETENIDO:' in raw or '# PARADA:' in raw:
        issues.append('El registro no termino normalmente o contiene una parada anticipada.')
    counts = {k: len(v) for k, v in valid.items()}
    enough = not immediate and all(v >= minimo for v in counts.values()) and not issues
    return {
        'archivo': str(csv_path.resolve()), 'filas': len(rows),
        'motor_apagado_desde_corte': True, 'nivel_freno_fijo': next(iter(levels)),
        'inmediato_exploratorio': immediate, 'corte_us': cut, 'aplicacion_us': applied, 'liberacion_us': released,
        'periodos_completos': counts, 'minimo_exploratorio_por_fase': minimo,
        'periodos_que_cruzan_eventos_excluidos': crossing,
        'periodos': valid, 'incidencias': issues,
        'resultado': ('INMEDIATO_EXPLORATORIO_NO_CUMPLE_PROTOCOLO_FREE' if immediate else 'DATOS_PARA_REVISAR' if enough else 'LECTURAS_INSUFICIENTES_O_INCIDENCIAS'),
        'alcance': 'El conteo minimo permite revisar el piloto; no valida un modelo ni demuestra velocidad cero. Freno se refiere a la orden al servo, no al instante de contacto mecanico.'
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--minimo', type=int, default=3)
    args = parser.parse_args()
    if args.minimo < 1:
        parser.error('--minimo debe ser positivo')
    try:
        report = comprobar(args.csv, args.minimo)
    except (ValueError, OSError, KeyError) as exc:
        raise SystemExit(f'No se pudo validar el piloto: {exc}')
    out = args.csv.with_name(args.csv.stem + '_comprobacion.json')
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(report['resultado'])
    print('Periodos nuevos completos:', report['periodos_completos'])
    print('Motor apagado desde el corte; nivel fijo U=', report['nivel_freno_fijo'])
    for issue in report['incidencias']:
        print(issue)
    print('Detalle:', out)


if __name__ == '__main__':
    main()
