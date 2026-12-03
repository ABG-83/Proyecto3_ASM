"""Experimentos finales (enunciado 2.6): lazo abierto vs PID, varias repeticiones y velocidades.

Uso:
    python comparar_finales.py --grupo "OA 73 rpm" oa_r1.csv oa_r2.csv oa_r3.csv \\
                               --grupo "PID 73 rpm" pid_r1.csv pid_r2.csv pid_r3.csv \\
                               [--grupo ...] [--salida carpeta]

Para cada corrida usa la MISMA referencia (rampa desde la velocidad inicial hasta WMIN en
RAMPA s, registradas por el firmware) y calcula, con la velocidad corregida por geometria:
  - RMSE e IAE de seguimiento (0,3 a 3,0 s desde que entra el freno);
  - RMSE con la velocidad promediada por vuelta (quita la oscilacion de una vez por vuelta);
  - tiempo hasta llegar a WMIN + 2 rpm (tiempo de frenado);
  - oscilaciones: cambios de signo del error (por vuelta) con histeresis de 1 rpm;
  - velocidad minima y si la rueda se bloqueo (fin por baja velocidad o sin pulsos);
  - saturacion de u (PID) y activaciones del antibloqueo (V4.0).
Por grupo: promedio +- desviacion estandar (variabilidad entre repeticiones).
No abre puertos ni mueve el banco.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

import banco_datos as B

BLOQUEO = ('BAJA_VELOCIDAD', 'SIN_PULSOS', 'PID_SIN_PULSOS')


def metricas(archivo):
    cfg = B.configuracion(archivo)
    t0 = cfg.get('t_freno')
    if t0 is None:
        raise ValueError(f'{archivo}: no hay ESCALON ni PID_SOSTENIDO_INICIO')
    ms = B.marcas(archivo)
    g = B.geometria(ms, t0)
    w0 = cfg['w0'] * 60 / (2 * math.pi) if 'w0' in cfg else cfg['rpm_inicial']
    wmin = cfg.get('wmin_rpm') or 40.0; R = cfg.get('rampa_s') or 2.5
    ref = B.rampa(w0, wmin, R)
    act = [m for m in ms if m.t > t0]
    t, w = B.rpm_corregida(act, g); t = t - t0
    sel = (t >= .3) & (t <= 3.0)
    e = w[sel] - ref(t[sel])
    dur = np.array([m.periodo for m in act])[sel]
    tv, vv = B.rpm_por_vuelta([m for m in ms if m.t > t0 - 1.5]); tv = tv - t0
    sv = (tv >= .3) & (tv <= 3.0)
    ev = vv[sv] - ref(tv[sv])
    osc, signo = 0, 0
    for x in ev:
        s = 1 if x > 1 else -1 if x < -1 else 0
        if s and signo and s != signo:
            osc += 1
        if s:
            signo = s
    llega = t[(w <= wmin + 2) & (t > 0)]
    fin = cfg.get('fin', '?')
    met = cfg.get('metricas', {})
    return dict(archivo=Path(archivo).stem, modo='PID' if 'kp' in cfg else 'OA', w0=w0, wmin=wmin, rampa=R,
                rmse=float(math.sqrt(np.mean(e ** 2))) if len(e) else float('nan'),
                iae=float(np.sum(np.abs(e) * dur)) if len(e) else float('nan'),
                rmse_vuelta=float(math.sqrt(np.mean(ev ** 2))) if len(ev) else float('nan'),
                t_frenado=float(llega[0]) if len(llega) else float('nan'),
                oscilaciones=osc, w_min=float(np.min(w[t > 0])) if np.any(t > 0) else float('nan'),
                bloqueo=any(b in fin for b in BLOQUEO), fin=fin,
                saturacion=met.get('saturado_pct', float('nan')), antibloqueo=cfg.get('antibloqueo_n', 0),
                t=t, w=w, tv=tv, vv=vv, ref=ref)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--grupo', nargs='+', action='append', required=True, metavar=('NOMBRE', 'CSV'))
    ap.add_argument('--salida', default='comparacion_finales')
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors='replace')      # consolas de Windows sin UTF-8: no fallar por τ, θ, µ, ±
    except (AttributeError, ValueError):
        pass
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    grupos = [(g[0], [metricas(f) for f in g[1:]]) for g in a.grupo]
    f = lambda x, n=1: '—' if x is None or (isinstance(x, float) and not np.isfinite(x)) else f'{x:.{n}f}'
    L = ['# Experimentos finales: lazo abierto vs PID', '',
         'Misma referencia para todas las corridas (rampa desde la velocidad inicial hasta WMIN). Velocidad corregida por la geometría de las marcas.', '',
         '| Grupo | Corrida | RMSE [rpm] | RMSE por vuelta [rpm] | IAE [rpm·s] | t frenado [s] | oscil. | w mín [rpm] | sat. [%] | antibloqueo | Fin |',
         '|---|---|---|---|---|---|---|---|---|---|---|']
    for nombre, rs in grupos:
        for r in rs:
            L.append(f"| {nombre} | {r['archivo']} | {f(r['rmse'])} | {f(r['rmse_vuelta'])} | {f(r['iae'], 2)} | {f(r['t_frenado'], 2)} | {r['oscilaciones']} | "
                     f"{f(r['w_min'])} | {f(r['saturacion'], 0)} | {r['antibloqueo']} | {r['fin']} |")
    L += ['', '## Resumen por grupo (promedio ± desviación entre repeticiones)', '',
          '| Grupo | n | RMSE [rpm] | RMSE por vuelta [rpm] | IAE [rpm·s] | t frenado [s] | bloqueos |', '|---|---|---|---|---|---|---|']
    for nombre, rs in grupos:
        def ms(k):
            v = np.array([r[k] for r in rs], float); v = v[np.isfinite(v)]
            return '—' if not len(v) else (f'{v.mean():.2f}' if len(v) == 1 else f'{v.mean():.2f} ± {v.std(ddof=1):.2f}')
        L.append(f"| {nombre} | {len(rs)} | {ms('rmse')} | {ms('rmse_vuelta')} | {ms('iae')} | {ms('t_frenado')} | {sum(r['bloqueo'] for r in rs)}/{len(rs)} |")
    L += ['', '**Por qué frenar más rápido no demuestra un mejor ABS:** un tiempo de frenado menor se puede lograr '
          'apretando más el freno, pero eso acerca la rueda al bloqueo (aquí: pasando ~1256 µs la rueda se detiene). '
          'Lo que importa es seguir una desaceleración alcanzable sin bloquear la rueda y con poca variabilidad; '
          'además, el banco no mide el deslizamiento rueda–vehículo, que es lo que define el desempeño de un ABS real.']
    (out / 'comparacion_finales.md').write_text('\n'.join(L) + '\n', encoding='utf-8')

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    C = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647']
    fig, axs = plt.subplots(1, len(grupos), figsize=(4.2 * len(grupos), 3.8), sharey=True, squeeze=False)
    for ax, (nombre, rs) in zip(axs[0], grupos):
        for k, r in enumerate(rs):
            s = (r['tv'] > -.3) & (r['tv'] < 3.05)
            ax.plot(r['tv'][s], r['vv'][s], color=C[k % 8], label=r['archivo'][-6:] + (' (bloqueó)' if r['bloqueo'] else ''))
        tt = np.linspace(0, 3, 200); ax.plot(tt, rs[0]['ref'](tt), '--', color='#666666', label='referencia')
        ax.set_title(nombre, loc='left', fontsize=10); ax.set_xlabel('tiempo desde que entra el freno [s]'); ax.grid(alpha=.3)
        ax.legend(fontsize=7)
    axs[0][0].set_ylabel('rpm (promedio por vuelta)')
    fig.tight_layout(); fig.savefig(out / 'comparacion_finales.png', dpi=140); plt.close(fig)
    print('\n'.join(L))
    return 0


if __name__ == '__main__':
    sys.exit(main())
