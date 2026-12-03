"""EXTRA 5 (V4.0): identificacion semiautomatica del modelo del freno.

Uso:
    python identificar_auto.py OA1.csv OA2.csv ... [--pid PID.csv ...] [--salida carpeta]

Para cada corrida de lazo abierto (OA con escalon de freno y motor sostenido):
  1. Corrige la geometria de las 8 marcas con la marcha estable previa al escalon.
  2. Ajusta por minimos cuadrados un modelo de primer orden con retardo (FOPDT)
       w(t) = w0 - D * (1 - exp(-(t - t0 - theta)/tau))    para t > t0 + theta
     comparando el PROMEDIO del modelo en cada intervalo entre marcas con la velocidad
     medida en ese intervalo (eso es lo que realmente mide el sensor).
Con todas las corridas:
  3. Arma la curva estatica (posicion del servo -> velocidad sostenida), la pendiente
     local K en la zona util y los parametros dinamicos (mediana de tau y theta).
  4. VALIDA con datos no usados en el ajuste:
       a) dejar-uno-fuera: predice cada corrida OA con el modelo armado SIN esa corrida;
       b) lazo cerrado: si se pasan corridas PID (--pid), simula el mismo PID del
          firmware sobre el modelo y compara con el banco.
  5. Escribe modelo_auto.json, informe_identificacion.md y figuras.

No abre puertos ni mueve el banco.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

import banco_datos as B

TS = 0.02


def respuesta(t, t0, w0, D, tau, theta):
    x = np.clip(t - t0 - theta, 0, None)
    return w0 - D * (1 - np.exp(-x / tau))


def promedio_intervalo(t_fin, periodo, t0, w0, D, tau, theta, n=12):
    k = (np.arange(n) + .5) / n
    tt = t_fin[:, None] - periodo[:, None] * (1 - k[None, :])
    return respuesta(tt, t0, w0, D, tau, theta).mean(axis=1)


def preparar(archivo):
    ms = B.marcas(archivo)
    cfg = B.configuracion(archivo)
    if 't_escalon' not in cfg:
        raise ValueError(f'{archivo}: no es una corrida OA con ESCALON')
    t0 = cfg['t_escalon']
    g = B.geometria(ms, t0)
    sel = [m for m in ms if t0 - 2.0 <= m.t <= t0 + 3.2 and m.estado in ('WARM', 'ACTIVE')]
    t_fin = np.array([m.t for m in sel]); per = np.array([m.periodo for m in sel])
    rpm = np.array([60 * (g[m.indice % 8] if g is not None else 1 / 8) / m.periodo for m in sel])
    pre = rpm[t_fin < t0]
    return dict(archivo=str(archivo), nombre=Path(archivo).stem, t0=t0, u=cfg['u_oa'], servo=int(cfg['servo_oa']),
                t_fin=t_fin, per=per, rpm=rpm, w0=float(np.mean(pre)), geometria=g is not None, fin=cfg.get('fin', '?'))


def ajustar(c):
    t0, w0 = c['t0'], c['w0']

    def res(p):
        D, tau, theta = p
        return promedio_intervalo(c['t_fin'], c['per'], t0, w0, D, tau, theta) - c['rpm']
    mejor = None
    for tau0 in (.1, .3, .6):
        for th0 in (.05, .2, .4):
            r = least_squares(res, [max(1, w0 - c['rpm'][-5:].mean()), tau0, th0], bounds=([-20, .02, 0], [90, 2, 1]))
            if mejor is None or r.cost < mejor.cost:
                mejor = r
    D, tau, theta = mejor.x
    c.update(D=float(D), tau=float(tau), theta=float(theta), w_ss=float(w0 - D), rmse=float(math.sqrt(np.mean(mejor.fun ** 2))))
    return c


def curva_estatica(corridas, w_libre):
    pts = sorted([(1225, w_libre)] + [(c['servo'], c['w_ss']) for c in corridas])
    xs = np.array([p[0] for p in pts], float); ys = np.array([p[1] for p in pts], float)
    # Monotona: el freno no puede acelerar la rueda (las diferencias pequenas son variacion entre corridas).
    ys = np.minimum.accumulate(ys)
    return xs, ys


def w_estatica(us, xs, ys):
    """Interpola la curva estatica; mas alla del ultimo punto extrapola con la ultima pendiente (zona de bloqueo)."""
    us = np.asarray(us, float)
    w = np.interp(us, xs, ys)
    if len(xs) >= 2:
        m = (ys[-1] - ys[-2]) / max(xs[-1] - xs[-2], 1e-9)
        w = np.where(us > xs[-1], ys[-1] + m * (us - xs[-1]), w)
    return np.maximum(w, 0)


def modelo_global(corridas):
    utiles = [c for c in corridas if c['D'] > 5]           # escalones con cambio claro: tau y theta identificables
    base = utiles if utiles else corridas
    tau = float(np.median([c['tau'] for c in base])); theta = float(np.median([c['theta'] for c in base]))
    w_libre = float(np.median([c['w0'] for c in corridas]))
    xs, ys = curva_estatica(corridas, w_libre)
    # Pendiente local en la zona util: los dos puntos de mayor freno.
    k_rpm_us = (ys[-2] - ys[-1]) / max(xs[-1] - xs[-2], 1e-9)
    return dict(tau=tau, theta=theta, w_libre=w_libre, curva_us=xs.tolist(), curva_rpm=ys.tolist(),
                K_rpm_por_us=float(k_rpm_us), servo_operacion=float((xs[-1] + xs[-2]) / 2), n_corridas=len(corridas),
                n_dinamicas=len(base))


def predecir_oa(c, mod):
    xs, ys = np.array(mod['curva_us']), np.array(mod['curva_rpm'])
    w_ss = float(w_estatica(c['servo'], xs, ys)); D = c['w0'] - w_ss
    pred = promedio_intervalo(c['t_fin'], c['per'], c['t0'], c['w0'], D, mod['tau'], mod['theta'])
    return pred, float(math.sqrt(np.mean((pred - c['rpm']) ** 2)))


def simular_pid(archivo, mod):
    """Mismo PI/PID del firmware (Euler, derivada filtrada sobre la medicion, saturacion y
    anti-windup condicional) sobre el modelo identificado (curva estatica + tau + theta).
    Tambien simula el SENSOR: 8 marcas con la geometria medida en esa corrida; el PID usa,
    como el firmware, la velocidad del ultimo intervalo completo (2*pi/(8*periodo)) retenida."""
    cfg = B.configuracion(archivo)
    linea = B.evento(archivo, '# V3.9_PIDEXP') or B.evento(archivo, '# V3.8_PIDEXP')
    m = B.campos(linea) if linea else {}
    u0us, u1us = m.get('mapa_u0_us', 1225), m.get('mapa_u1_us', 1350)
    kp, ki, kd = cfg['kp'], cfg['ki'], cfg['kd']; umax = cfg.get('umax') or .75; uff = cfg.get('uff') or 0
    w0 = cfg['w0'] * 60 / (2 * math.pi); wmin = cfg['wmin'] * 60 / (2 * math.pi); R = cfg['rampa_s']
    ref = B.rampa(w0, wmin, R)
    ms = B.marcas(archivo); g = B.geometria(ms, cfg['t_pid'])
    g = g if g is not None else np.full(8, 1 / 8)
    bordes = np.cumsum(g)                                  # posicion (en vueltas) de cada marca
    xs, ys = np.array(mod['curva_us']), np.array(mod['curva_rpm'])
    dt = .001; n = int(3.0 / dt); retardo = int(round(mod['theta'] / dt))
    w = w0; integ = min(uff, umax); u = integ; cola = [u] * max(retardo, 1); der = 0
    w_med = w0; prev = w_med * 2 * math.pi / 60
    ang = 0.0; j = 0; t_marca = 0.0
    t_out, w_out, u_out = [], [], []
    for k in range(n):
        t = k * dt
        if k % int(TS / dt) == 0:
            wr = w_med * 2 * math.pi / 60
            e = wr - float(ref(t)) * 2 * math.pi / 60
            a = .05 / (.05 + TS)
            der = a * der + (1 - a) * (wr - prev) / TS; prev = wr
            base = kp * e + kd * der; nxt = min(max(integ + ki * e * TS, 0), umax); raw = base + nxt
            if (0 <= raw <= umax) or (raw > umax and e < 0) or (raw < 0 and e > 0):
                integ = nxt
            u = min(max(base + integ, 0), umax)
        cola.append(u); ud = cola.pop(0)
        us = u0us + ud * (u1us - u0us) if ud > 0 else u0us
        w += dt * (float(w_estatica(us, xs, ys)) - w) / mod['tau']
        ang += max(w, 0) / 60 * dt                         # vueltas recorridas
        while ang >= bordes[j % 8] + (j // 8):
            per = t - t_marca
            if t_marca > 0 and per > 0:
                w_med = 60 / (8 * per)                     # como el firmware: supone marcas iguales
            t_marca = t; j += 1
        t_out.append(t); w_out.append(w); u_out.append(u)
    return np.array(t_out), np.array(w_out), np.array(u_out), ref, cfg


def comparar_pid(archivo, mod):
    t, w, u, ref, cfg = simular_pid(archivo, mod)
    ms = B.marcas(archivo); g = B.geometria(ms, cfg['t_pid'])
    tm, rpm = B.rpm_corregida([x for x in ms if x.t > cfg['t_pid']], g)
    tm = tm - cfg['t_pid']; sel = (tm > 0) & (tm < 3)
    pred = np.interp(tm[sel], t, w)
    tv, vv = B.rpm_por_vuelta(ms); tv = tv - cfg['t_pid']; sv = (tv > .3) & (tv < 3)
    rv = float(math.sqrt(np.mean((np.interp(tv[sv], t, w) - vv[sv]) ** 2))) if sv.any() else float('nan')
    return dict(nombre=Path(archivo).stem, rmse=float(math.sqrt(np.mean((pred - rpm[sel]) ** 2))), rmse_vuelta=rv,
                t_sim=t, w_sim=w, t_med=tm[sel], w_med=rpm[sel], t_vuelta=tv[sv], w_vuelta=vv[sv], ref=ref, fin=cfg.get('fin'))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('oa', nargs='+', help='corridas OA (CSV)')
    ap.add_argument('--pid', nargs='*', default=[], help='corridas PID para validar en lazo cerrado')
    ap.add_argument('--salida', default='identificacion_auto')
    ap.add_argument('--sin-graficas', action='store_true')
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors='replace')      # consolas de Windows sin UTF-8: no fallar por τ, θ, µ, ±
    except (AttributeError, ValueError):
        pass
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)

    corridas = [ajustar(preparar(f)) for f in a.oa]
    corridas.sort(key=lambda c: c['servo'])
    mod = modelo_global(corridas)
    loo = []
    for i, c in enumerate(corridas):
        otras = corridas[:i] + corridas[i + 1:]
        if len(otras) < 2:
            continue
        _, r = predecir_oa(c, modelo_global(otras))
        loo.append(dict(nombre=c['nombre'], servo=c['servo'], rmse=r, rmse_ajuste=c['rmse']))
    pids = [comparar_pid(f, mod) for f in a.pid]

    K_rad_por_u = mod['K_rpm_por_us'] * 125 * 2 * math.pi / 60      # u=1 recorre 125 us (1225 -> 1350)
    resumen = dict(
        fecha_datos='ver nombres de archivo', ts_s=TS,
        modelo='P(s) = -K e^(-theta s) / (tau s + 1), linealizado en la zona util del freno',
        K_rpm_por_us=mod['K_rpm_por_us'], K_rad_s_por_u=K_rad_por_u, tau_s=mod['tau'], theta_s=mod['theta'],
        servo_operacion_us=mod['servo_operacion'],
        polo_s=-1 / mod['tau'], ceros_s=[], polo_z=math.exp(-TS / mod['tau']), retardo_muestras=round(mod['theta'] / TS),
        curva_estatica=dict(servo_us=mod['curva_us'], rpm=mod['curva_rpm']), w_libre_rpm=mod['w_libre'],
        corridas=[{k: (round(v, 4) if isinstance(v, float) else v) for k, v in c.items() if k not in ('t_fin', 'per', 'rpm')} for c in corridas],
        validacion_dejar_uno_fuera=loo,
        validacion_lazo_cerrado=[dict(nombre=p['nombre'], rmse_rpm=p['rmse'], rmse_vuelta_rpm=p['rmse_vuelta'], fin=p['fin']) for p in pids])
    (out / 'modelo_auto.json').write_text(json.dumps(resumen, indent=1, ensure_ascii=False), encoding='utf-8')

    L = ['# Identificación semiautomática (extra 5)', '',
         f'Modelo: **P(s) = −K·e^(−θs)/(τs+1)** con K = {mod["K_rpm_por_us"]:.2f} rpm/µs '
         f'({K_rad_por_u:.1f} rad/s por unidad de u), τ = {mod["tau"]:.3f} s, θ = {mod["theta"]:.3f} s.', '',
         f'Polo en s = {-1 / mod["tau"]:.2f} rad/s (z = {math.exp(-TS / mod["tau"]):.4f} con Ts = 20 ms), sin ceros finitos; '
         f'el retardo equivale a {round(mod["theta"] / TS)} muestras (z^-{round(mod["theta"] / TS)}).', '',
         '| Corrida | Servo [µs] | w0 [rpm] | w sostenida [rpm] | ΔW [rpm] | τ [s] | θ [s] | RMSE ajuste [rpm] |', '|---|---|---|---|---|---|---|---|']
    for c in corridas:
        L.append(f"| {c['nombre']} | {c['servo']} | {c['w0']:.1f} | {c['w_ss']:.1f} | {c['D']:.1f} | {c['tau']:.3f} | {c['theta']:.3f} | {c['rmse']:.2f} |")
    L += ['', f"τ y θ = mediana de las {mod['n_dinamicas']} corridas con cambio > 5 rpm (con cambios pequeños τ y θ no son identificables).", '',
          '## Validación con datos no usados en el ajuste', '', '| Corrida predicha (excluida del ajuste) | Servo [µs] | RMSE predicción [rpm] | RMSE ajuste propio [rpm] |', '|---|---|---|---|']
    for v in loo:
        L.append(f"| {v['nombre']} | {v['servo']} | {v['rmse']:.2f} | {v['rmse_ajuste']:.2f} |")
    if pids:
        L += ['', '| Corrida PID (lazo cerrado, simulada con el modelo) | RMSE por intervalo [rpm] | RMSE promedio por vuelta [rpm] | Fin en el banco |', '|---|---|---|---|']
        for p in pids:
            L.append(f"| {p['nombre']} | {p['rmse']:.2f} | {p['rmse_vuelta']:.2f} | {p['fin']} |")
        L += ['', 'El RMSE por intervalo incluye la oscilación de una vez por vuelta (rueda algo descentrada: la zapata aprieta más '
              'en una parte de la vuelta), que el modelo lineal no representa. El promedio por vuelta compara lo que el modelo sí describe.']
    L += ['', 'Limitaciones: el freno es muy no lineal (curva estática); el modelo lineal solo vale cerca del punto de operación. '
          'Fuera del último punto medido la curva se extrapola con la última pendiente (zona de bloqueo).']
    (out / 'informe_identificacion.md').write_text('\n'.join(L) + '\n', encoding='utf-8')

    if not a.sin_graficas:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        C = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647']
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4))
        for k, c in enumerate(corridas):
            col = C[k % len(C)]
            a1.plot(c['t_fin'] - c['per'] / 2 - c['t0'], c['rpm'], '.', ms=3, color=col, alpha=.5)
            tt = np.linspace(-1, 3, 400)
            a1.plot(tt, respuesta(tt + c['t0'], c['t0'], c['w0'], c['D'], c['tau'], c['theta']), color=col, lw=2, label=f"{c['servo']} µs")
        a1.set_xlabel('tiempo desde el escalón [s]'); a1.set_ylabel('rpm (corregida por geometría)'); a1.legend(fontsize=8); a1.grid(alpha=.3)
        a1.set_title('Ajuste FOPDT por corrida', loc='left', fontsize=10)
        a2.plot(mod['curva_us'], mod['curva_rpm'], 'o-', color=C[0]); a2.set_xlabel('servo [µs]'); a2.set_ylabel('rpm sostenida'); a2.grid(alpha=.3)
        a2.set_title('Curva estática identificada', loc='left', fontsize=10)
        fig.tight_layout(); fig.savefig(out / 'identificacion_auto.png', dpi=140); plt.close(fig)
        if pids:
            fig, ax = plt.subplots(figsize=(7.5, 4))
            for k, p in enumerate(pids):
                ax.plot(p['t_med'], p['w_med'], '.', ms=3, color=C[k % 8], alpha=.35)
                ax.plot(p['t_vuelta'], p['w_vuelta'], ':', lw=1.6, color=C[k % 8])
                ax.plot(p['t_sim'], p['w_sim'], color=C[k % 8], label=f"{p['nombre']} (RMSE {p['rmse']:.1f})")
            tt = np.linspace(0, 3, 300); ax.plot(tt, pids[0]['ref'](tt), '--', color='#666666', label='referencia')
            ax.set_xlabel('tiempo desde el inicio del PID [s]'); ax.set_ylabel('rpm'); ax.legend(fontsize=7); ax.grid(alpha=.3)
            ax.set_title('Lazo cerrado: banco (puntos por intervalo, punteado por vuelta) vs modelo (continuo)', loc='left', fontsize=10)
            fig.tight_layout(); fig.savefig(out / 'validacion_lazo_cerrado.png', dpi=140); plt.close(fig)
    print('\n'.join(L))
    print(f'\nArchivos en {out}/')
    return 0


if __name__ == '__main__':
    sys.exit(main())
