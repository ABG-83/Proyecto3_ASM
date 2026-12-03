"""Diseño y análisis del controlador digital con el modelo identificado (V4.0).

Uso:
    python disenar_v40.py identificacion_auto/modelo_auto.json [--salida carpeta]

Calcula, con el modelo de identificar_auto.py:
  - retardo efectivo del lazo: theta (planta) + Ts/2 (retenedor) + T_marca (sensor de 8 marcas:
    la velocidad es el promedio del ultimo intervalo y se retiene hasta la siguiente marca);
  - ganancias SIMC (Skogestad) de referencia;
  - para cada juego de ganancias (D4, SIMC, las 'viejas' que bloqueaban): cero y polo del PI,
    polos del lazo cerrado en z, margenes de fase y de ganancia;
  - EXTRA 2: el mismo PI con Ts = 20, 60, 100 y 200 ms;
  - EXTRA 3: K local en dos regiones de la curva estatica y margenes con cada juego.
No abre puertos ni mueve el banco.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import control as ct
import numpy as np

US_POR_U = 125.0          # u = 1 recorre 1225 -> 1350 us en V3.9/V4.0 (calibracion actual)


def planta_z(K, tau, theta_eff, Ts):
    d = int(round(theta_eff / Ts))
    G = ct.c2d(ct.tf([K], [tau, 1]), Ts, 'zoh')
    return G * ct.tf([1], [1] + [0] * d, Ts), d


def pi_z(kp, ki, Ts):
    # Firmware: integral += ki*e*Ts ; u = kp*e + integral   ->  C(z) = ((kp+ki*Ts) z - kp)/(z-1)
    return ct.tf([kp + ki * Ts, -kp], [1, -1], Ts)


def margenes(L, Ts):
    """Margen de fase y de ganancia leidos de la respuesta en frecuencia de L(e^{jwTs})."""
    w = np.logspace(-2, np.log10(np.pi / Ts * .999), 20000)
    num, den = [np.ravel(x) for x in ct.tfdata(L)]
    z = np.exp(1j * w * Ts)
    H = np.polyval(num, z) / np.polyval(den, z)
    mag = np.abs(H); fase = np.unwrap(np.angle(H)) * 180 / np.pi
    pm = gm_db = wc = float('nan')
    i = np.where((mag[:-1] >= 1) & (mag[1:] < 1))[0]
    if len(i):
        k = i[0]; wc = float(w[k]); pm = float(180 + fase[k])
    j = np.where((fase[:-1] > -180) & (fase[1:] <= -180))[0]
    if len(j):
        gm_db = float(-20 * np.log10(mag[j[0]]))
    return pm, gm_db, wc


def analizar(K, tau, theta_eff, Ts, kp, ki):
    G, d = planta_z(K, tau, theta_eff, Ts)
    C = pi_z(kp, ki, Ts)
    L = C * G
    pm, gm_db, wc = margenes(L, Ts)
    T = ct.feedback(L, 1)
    p = ct.poles(T)
    return dict(d=d, cero_pi=float(kp / (kp + ki * Ts)), polo_pi=1.0, polo_planta=float(math.exp(-Ts / tau)),
                polos=p, max_modulo=float(max(abs(p))), estable=bool(max(abs(p)) < 1),
                mf_grados=pm, mg_db=gm_db, wc=wc)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('modelo')
    ap.add_argument('--salida', default=None)
    ap.add_argument('--rpm-operacion', type=float, default=55.0, help='velocidad tipica para el retardo del sensor')
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors='replace')      # consolas de Windows sin UTF-8: no fallar por τ, θ, µ, ±
    except (AttributeError, ValueError):
        pass
    M = json.loads(Path(a.modelo).read_text(encoding='utf-8'))
    out = Path(a.salida) if a.salida else Path(a.modelo).parent
    out.mkdir(parents=True, exist_ok=True)

    tau, theta = M['tau_s'], M['theta_s']
    K = M['K_rpm_por_us'] * US_POR_U * 2 * math.pi / 60          # rad/s por unidad de u (zona util)
    t_marca = 60 / (8 * a.rpm_operacion)
    Ts = .02
    theta_eff = theta + Ts / 2 + t_marca
    tc = theta_eff
    simc_kp = tau / (K * (tc + theta_eff)); simc_ti = min(tau, 4 * (tc + theta_eff)); simc_ki = simc_kp / simc_ti

    juegos = {'D4 (banco)': (.015, .12), 'SIMC (tau_c = theta_ef)': (simc_kp, simc_ki), 'Viejas (bloqueaban)': (.04, .25)}
    res = {n: analizar(K, tau, theta_eff, Ts, kp, ki) for n, (kp, ki) in juegos.items()}
    ts_tab = {int(round(t * 1000)): analizar(K, tau, theta + t / 2 + t_marca, t, .015, .12) for t in (.02, .06, .10, .20)}

    xs, ys = np.array(M['curva_estatica']['servo_us']), np.array(M['curva_estatica']['rpm'])
    pend = np.diff(ys) / np.diff(xs)
    K_alta = float(-np.mean(pend[:max(1, len(pend) - 1)])) * US_POR_U * 2 * math.pi / 60   # poco freno (velocidad alta)
    K_baja = float(-pend[-1]) * US_POR_U * 2 * math.pi / 60                                   # mucho freno (velocidad baja)
    reg = {}
    for nombre, Kr in (('ALTA (poco freno)', K_alta), ('BAJA (mucho freno)', K_baja)):
        for jn, (kp, ki) in (('D4 0.015/0.12', (.015, .12)), ('BAJA 0.010/0.08', (.010, .08))):
            reg[(nombre, jn)] = (Kr, analizar(Kr, tau, theta_eff, Ts, kp, ki))

    f = lambda x, n=2: '—' if not np.isfinite(x) else f'{x:.{n}f}'
    L = ['# Diseño del controlador digital (V4.0, modelo identificado)', '',
         f'Modelo: K = {K:.1f} rad/s por unidad de u, τ = {tau:.3f} s, θ_planta = {theta:.3f} s. '
         f'Retardo efectivo a {a.rpm_operacion:.0f} rpm: θ_ef = θ + Ts/2 + T_marca = {theta:.3f} + {Ts / 2:.3f} + {t_marca:.3f} = **{theta_eff:.3f} s** '
         f'({round(theta_eff / Ts)} muestras).', '',
         f'Polo de la planta: s = {-1 / tau:.2f} → z = e^(−Ts/τ) = {math.exp(-Ts / tau):.4f}. Sin ceros finitos. '
         f'El PI agrega un polo en z = 1 (integrador) y un cero en z = kp/(kp+ki·Ts).', '',
         f'SIMC (τc = θ_ef): KP = {simc_kp:.4f}, KI = {simc_ki:.4f} (Ti = {simc_ti:.3f} s).', '',
         '| Ganancias | KP | KI | cero PI (z) | máx \\|polo LC\\| | estable | MF [°] | MG [dB] |', '|---|---|---|---|---|---|---|---|']
    for n, (kp, ki) in juegos.items():
        r = res[n]
        L.append(f"| {n} | {kp:.4f} | {ki:.4f} | {r['cero_pi']:.4f} | {r['max_modulo']:.4f} | {'sí' if r['estable'] else 'NO'} | {f(r['mf_grados'], 0)} | {f(r['mg_db'], 1)} |")
    L += ['', '## Extra 2: periodo de muestreo del PID (D4, mismo KP y KI)', '',
          'El servo y el lazo siguen a 20 ms; el PID calcula cada Ts y retiene u (comando `TSxx`).', '',
          '| Ts [ms] | retardo [muestras] | polo planta (z) | cero PI (z) | máx \\|polo LC\\| | MF [°] | MG [dB] |', '|---|---|---|---|---|---|---|']
    for t, r in ts_tab.items():
        L.append(f"| {t} | {r['d']} | {r['polo_planta']:.4f} | {r['cero_pi']:.4f} | {r['max_modulo']:.4f} | {f(r['mf_grados'], 0)} | {f(r['mg_db'], 1)} |")
    L += ['', 'Como el retardo del sensor y del freno (≈ θ_ef) domina, subir Ts de 20 a 60–100 ms cambia poco el margen; '
          'a 200 ms el retenedor agrega 100 ms de retardo y el margen cae.', '',
          '## Extra 3: regiones de operación', '',
          f'Pendiente de la curva estática: K_ALTA ≈ {K_alta:.1f} rad/s/u (poco freno, velocidades altas) y '
          f'K_BAJA ≈ {K_baja:.1f} rad/s/u (mucho freno, velocidades bajas). La planta es ~{K_baja / max(K_alta, 1e-9):.1f} veces más sensible abajo.', '',
          '| Región | K [rad/s/u] | Ganancias | MF [°] | MG [dB] | estable |', '|---|---|---|---|---|---|']
    for (nr, jn), (Kr, r) in reg.items():
        L.append(f"| {nr} | {Kr:.1f} | {jn} | {f(r['mf_grados'], 0)} | {f(r['mg_db'], 1)} | {'sí' if r['estable'] else 'NO'} |")
    L += ['', 'Con el mismo PI, el margen se reduce mucho en la región BAJA; por eso REG1 usa ganancias menores (KPB/KIB) cuando la referencia baja de WREG.']
    (out / 'informe_diseno.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    json.dump(dict(K=K, tau=tau, theta=theta, theta_ef=theta_eff, simc=dict(kp=simc_kp, ki=simc_ki),
                   juegos={n: {k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in r.items() if k != 'polos'} for n, r in res.items()},
                   ts={t: {k: v for k, v in r.items() if k != 'polos'} for t, r in ts_tab.items()}),
              open(out / 'diseno.json', 'w'), indent=1, default=float)

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    C = ['#257de0', '#f47230', '#00b894', '#f2a600']
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.4))
    th = np.linspace(0, 2 * np.pi, 400)
    for ax, zoom in zip(axs, (False, True)):
        ax.plot(np.cos(th), np.sin(th), color='#666666', lw=1)
        for k, (n, r) in enumerate(res.items()):
            ax.scatter(r['polos'].real, r['polos'].imag, marker='x', s=36, color=C[k], label=None if zoom else n)
        r = res['D4 (banco)']
        ax.scatter([r['cero_pi']], [0], marker='o', s=50, facecolors='none', edgecolors=C[0], label=None if zoom else 'cero PI (D4)')
        ax.scatter([r['polo_planta']], [0], marker='x', s=50, color='#191919', label=None if zoom else 'polo planta')
        ax.set_aspect('equal'); ax.grid(alpha=.3); ax.set_xlabel('Re(z)'); ax.set_ylabel('Im(z)')
        if zoom:
            ax.set_xlim(.7, 1.05); ax.set_ylim(-.18, .18); ax.set_title('Acercamiento cerca de z = 1', loc='left', fontsize=10)
        else:
            ax.set_xlim(-1.2, 1.2); ax.set_ylim(-1.2, 1.2); ax.set_title('Polos del lazo cerrado (Ts = 20 ms)', loc='left', fontsize=10)
    fig.legend(loc='lower center', ncol=5, fontsize=8); fig.tight_layout(rect=(0, .08, 1, 1))
    fig.savefig(out / 'polos_ceros_v40.png', dpi=140); plt.close(fig)
    print('\n'.join(L))
    return 0


if __name__ == '__main__':
    sys.exit(main())
