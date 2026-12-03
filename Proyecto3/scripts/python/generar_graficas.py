"""Genera las graficas de la defensa/informe a partir de los datos del repo (V4.0).

Uso (desde Proyecto3/scripts/python):
    python generar_graficas.py [--salida ../../documentacion/figuras]

Usa las corridas reales del 03/12/2026 en datos/validacion_seguridad (listas OA, PID y REP de
abajo; para usar corridas nuevas, cambiar esos nombres). Ejecuta tambien identificar_auto.py
(modelo + validacion) y disenar_v40.py (polos, ceros y margenes), asi todas las figuras usan el
mismo modelo identificado.

Figuras: 01 lazo abierto, 02 curva estatica, 03 polos y ceros en z, 04 Bode con margenes,
05 PID D4, 06 comparacion de ganancias, 07 validacion en lazo cerrado, 08 repetibilidad de D4,
09 ajuste de la identificacion, 10 polos (SIMC/D4/viejas). Ademas resumen.json con los numeros.
No abre puertos ni mueve el banco.
"""
import argparse, json, math, re, shutil, sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import control as ct

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import leer_ensayo as L
import comparar_finales as _CF
import disenar_v40 as _DV
import identificar_auto as _IA

ROOT = AQUI.parents[1]
DATOS = ROOT / 'datos' / 'validacion_seguridad'
_ap = argparse.ArgumentParser(description='Genera las graficas de la defensa')
_ap.add_argument('--salida', default=str(ROOT / 'documentacion' / 'figuras'))
_args = _ap.parse_args()
OUT_P = Path(_args.salida); OUT_P.mkdir(parents=True, exist_ok=True)
OUT = str(OUT_P) + '/'
D5 = D6 = str(DATOS) + '/'
OA = {0.10: D5+'v39_pidexp_diagnostico_20261203_021403', 0.12: D5+'v39_pidexp_diagnostico_20261203_021423',
      0.15: D5+'v39_pidexp_diagnostico_20261203_021505', 0.20: D5+'v39_pidexp_diagnostico_20261203_021537'}
PID = {'D1': D5+'v39_pidexp_diagnostico_20261203_021610', 'D2': D5+'v39_pidexp_diagnostico_20261203_021653',
       'D3': D5+'v39_pidexp_diagnostico_20261203_021736', 'D5': D6+'v39_pidexp_diagnostico_20261203_022945',
       'D4': D6+'v39_pidexp_diagnostico_20261203_023018'}
REP = [('r1 (02:30)', PID['D4']), ('r2 (02:37)', D5+'D420261203_023721'), ('r3 (02:37)', D5+'D420261203_023748'), ('r4 (02:38)', D5+'D420261203_023839')]

# Modelo identificado y diseno (mismos scripts del repo)
_ID = OUT_P / 'identificacion'
_IA.main([b + '.csv' for b in OA.values()] + ['--pid'] + [b + '.csv' for _, b in REP] + ['--salida', str(_ID)])
_DV.main([str(_ID / 'modelo_auto.json')])
C = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac']   # slots categoricos en orden
INK, INK2, GRID = '#191919', '#666666', '#e6e6e6'
RPM = 60/(2*math.pi)

plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10, 'axes.edgecolor': INK2,
    'axes.labelcolor': INK, 'xtick.color': INK2, 'ytick.color': INK2, 'axes.grid': True,
    'grid.color': GRID, 'grid.linewidth': .8, 'axes.spines.top': False, 'axes.spines.right': False,
    'lines.linewidth': 2, 'legend.frameon': False, 'figure.dpi': 150})


def marcas(base):
    rows, _ = L.leer_ensayo(base+'.csv')
    return [(r['t_ms']/1000, r['periodo_s'], r['servo_us']) for r in rows if r.get('nueva') and r['periodo_s']]


def evento(base, patron):
    for l in open(base+'.txt', encoding='utf-8', errors='replace'):
        m = re.search(patron, l)
        if m: return m
    return None


def prom_vuelta(m):
    """Velocidad promediada en 8 intervalos (una vuelta) centrada; quita el patron de marcas desiguales."""
    t, v = [], []
    for i in range(4, len(m)-4):
        w = m[i-4:i+4]; T = sum(p for _, p, _ in w)
        t.append(w[0][0]-w[0][1]+T/2); v.append(60/T)
    return np.array(t), np.array(v)


# ---------- 1. Lazo abierto: escalones de U ----------
fig, ax = plt.subplots(figsize=(7.5, 4))
estatico = []
for k, (U, base) in enumerate(OA.items()):
    m = marcas(base); t0 = int(evento(base, r'ESCALON t_us=(\d+)')[1])/1e6
    t, v = prom_vuelta(m)
    ax.plot(t-t0, v, color=C[k], label=f'U={U:.2f} ({m[-2][2]} µs)')
    pre = [60/(8*p) for tt, p, _ in m if t0-2 < tt < t0]; post = [p for tt, p, _ in m if t0+.5 < tt < t0+3.1]
    n = len(post)//8*8
    estatico.append((U, m[-2][2], np.mean(pre), 60/(sum(post[:n])/(n/8))))
ax.axvline(0, color=INK2, lw=1, ls='--'); ax.text(0.05, 58, 'entra el freno\n(servo fijo)', color=INK2, fontsize=9)
ax.set_xlim(-2, 3.1); ax.set_xlabel('tiempo desde el escalón [s]'); ax.set_ylabel('velocidad [rpm] (promedio por vuelta)')
ax.set_title('Lazo abierto: escalones de freno con motor sostenido (MPWM110)', loc='left', fontsize=11, color=INK)
ax.legend(loc='lower left', ncol=2); fig.tight_layout(); fig.savefig(OUT+'01_lazo_abierto.png'); plt.close(fig)

# ---------- 2. Curva estatica ----------
w_libre = np.mean([e[2] for e in estatico])
xs = [1225]+[e[1] for e in estatico]; ys = [w_libre]+[e[3] for e in estatico]
fig, ax = plt.subplots(figsize=(7.5, 4))
ax.axvspan(1238, 1252, color='#cce3fd', alpha=.6, lw=0); ax.text(1239, 44, 'zona útil\n(~15 µs)', color=INK2, fontsize=9)
ax.axvspan(1256, 1266, color='#fde2d4', alpha=.8, lw=0); ax.text(1256.5, 44, 'bloquea la\nrueda (PID)', color=INK2, fontsize=9)
ax.plot(xs, ys, color=C[0], marker='o', ms=8, mec='white', mew=2)
ax.text(1225.5, 76.5, 'sin freno (preposición)', color=INK2, fontsize=8.5)
for x, y in zip(xs, ys): ax.annotate(f'{y:.0f}', (x, y), textcoords='offset points', xytext=(6, 6), color=INK, fontsize=9)
ax.set_xlim(1222, 1268); ax.set_ylim(38, 80)
ax.set_xlabel('posición del servo [µs]'); ax.set_ylabel('velocidad sostenida [rpm]')
ax.set_title('Curva estática del freno (cada punto: promedio de 2,5 s de una corrida OA)', loc='left', fontsize=11, color=INK)
fig.tight_layout(); fig.savefig(OUT+'02_curva_estatica.png'); plt.close(fig)

# ---------- modelo identificado (identificar_auto.py + disenar_v40.py) ----------
_M = json.load(open(_ID / 'modelo_auto.json', encoding='utf-8')); _Dz = json.load(open(_ID / 'diseno.json'))
K_rpm = _M['K_rad_s_por_u'] * RPM                           # rpm por unidad de u (zona util)
K = _M['K_rad_s_por_u']                                     # rad/s por unidad de u
tau, theta, Ts = _M['tau_s'], _Dz['theta_ef'], 0.02          # theta = retardo efectivo (freno + Ts/2 + sensor)
theta_planta = _M['theta_s']
d = int(round(theta/Ts))
G = ct.c2d(ct.tf([K], [tau, 1]), Ts, 'zoh') * ct.tf([1], [1]+[0]*d, Ts)   # +K: el PID ya usa e=w-ref (accion inversa)


def PI(kp, ki):          # implementacion del firmware: integral += ki*e*Ts ; u = kp*e + integral
    return ct.tf([kp+ki*Ts, -kp], [1, -1], Ts)


GAN = {'D4 (KP0.015 KI0.12)': (0.015, 0.12), 'Viejas (KP0.04 KI0.25)': (0.04, 0.25)}
res = {}
for nombre, (kp, ki) in GAN.items():
    Lz = PI(kp, ki)*G
    pm, gm_db_, wp = _DV.margenes(Lz, Ts); gm = 10**(gm_db_/20)
    T = ct.feedback(Lz, 1)
    res[nombre] = dict(gm=gm, pm=pm, wp=wp, polos=ct.poles(T), ceros=ct.zeros(PI(kp, ki)), maxr=max(abs(ct.poles(T))))

# ---------- 3. Polos y ceros en z ----------
fig, axs = plt.subplots(1, 2, figsize=(9, 4.3))
th = np.linspace(0, 2*np.pi, 400)
for ax, zoom in zip(axs, [False, True]):
    ax.plot(np.cos(th), np.sin(th), color=INK2, lw=1)
    for k, (nombre, r) in enumerate(res.items()):
        p = r['polos']
        ax.scatter(p.real, p.imag, marker='x', s=40, color=C[k], linewidths=2, label=f'{nombre}: polos LC' if not zoom else None, zorder=3)
    z_pl = np.exp(-Ts/tau)
    ax.scatter([z_pl], [0], marker='x', s=60, color=INK, linewidths=1.5, label='polo planta' if not zoom else None, zorder=4)
    cz = res['D4 (KP0.015 KI0.12)']['ceros'][0].real
    ax.scatter([cz], [0], marker='o', s=60, facecolors='none', edgecolors=C[0], linewidths=2, label='cero PI (D4)' if not zoom else None, zorder=4)
    ax.set_aspect('equal'); ax.set_xlabel('Re(z)'); ax.set_ylabel('Im(z)')
    if zoom:
        ax.set_xlim(.75, 1.05); ax.set_ylim(-.15, .15); ax.set_title('Acercamiento cerca de z = 1', fontsize=10, color=INK, loc='left')
    else:
        ax.set_xlim(-1.2, 1.2); ax.set_ylim(-1.2, 1.2); ax.set_title('Lazo cerrado en z (Ts = 20 ms)', fontsize=10, color=INK, loc='left')
fig.legend(loc='lower center', ncol=4, fontsize=8.5); fig.tight_layout(rect=(0, .08, 1, 1))
fig.savefig(OUT+'03_polos_ceros_z.png'); plt.close(fig)

# ---------- 4. Bode con margenes (D4) ----------
kp, ki = GAN['D4 (KP0.015 KI0.12)']
w = np.logspace(-1, np.log10(np.pi/Ts*.99), 600)
Lz = PI(kp, ki)*G
resp = Lz(np.exp(1j*w*Ts))
mag = 20*np.log10(abs(resp)); ph = np.unwrap(np.angle(resp))*180/np.pi
fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.5, 5), sharex=True)
a1.semilogx(w, mag, color=C[0]); a1.axhline(0, color=INK2, lw=1); a1.set_ylabel('|L| [dB]')
a2.semilogx(w, ph, color=C[0]); a2.axhline(-180, color=INK2, lw=1); a2.set_ylabel('fase [°]'); a2.set_xlabel('ω [rad/s]')
r = res['D4 (KP0.015 KI0.12)']
a1.axvline(r['wp'], color=C[1], lw=1, ls='--'); a2.axvline(r['wp'], color=C[1], lw=1, ls='--')
a2.annotate(f"margen de fase ≈ {r['pm']:.0f}°", (r['wp'], -180+r['pm']), xytext=(10, 10), textcoords='offset points', color=INK, fontsize=9)
a1.set_title(f"Bode del lazo L = C·P (D4, modelo identificado) · margen de ganancia ≈ {r['gm']:.1f} ({20*np.log10(r['gm']):.0f} dB)", loc='left', fontsize=10, color=INK)
a2.set_ylim(-400, 0); fig.tight_layout(); fig.savefig(OUT+'04_bode_margenes.png'); plt.close(fig)

# ---------- 5. Mejor PID (D4): real vs referencia + u ----------
def pid_datos(base):
    st = evento(base, r'PID_SOSTENIDO_INICIO t_us=(\d+) w0=([\d.]+) wmin=([\d.]+) rampa_s=([\d.]+)')
    t0, w0, wmin, R = int(st[1])/1e6, float(st[2]), float(st[3]), float(st[4])
    ciclos = []
    for l in open(base+'.txt', encoding='utf-8', errors='replace'):
        if l.startswith('# PID_CICLO'):
            c = dict(re.findall(r'(\w+)=([-\d.]+)', l)); ciclos.append((int(c['t_us'])/1e6-t0, float(c['u']), float(c['w_usada'])*RPM))
    ref = lambda t: max(wmin, w0-(w0-wmin)*t/R)*RPM
    m = marcas(base); tv, vv = prom_vuelta(m)
    return t0, ref, ciclos, m, tv-t0, vv


t0, ref, ciclos, m, tv, vv = pid_datos(PID['D4'])
tc = np.array([c[0] for c in ciclos])
fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.5, 5.2), sharex=True, gridspec_kw={'height_ratios': [2.2, 1]})
a1.plot(tc, [ref(t) for t in tc], color=INK2, lw=1.5, ls='--', label='referencia (rampa)')
a1.step(tc, [c[2] for c in ciclos], where='post', color=C[0], lw=1, alpha=.45, label='medida por marca (la que usa el PID)')
sel = (tv > -.2) & (tv < 3.05)
a1.plot(tv[sel], vv[sel], color=C[0], lw=2.4, label='promedio por vuelta')
a1.set_ylabel('velocidad [rpm]'); a1.legend(loc='lower left', fontsize=8.5)
a1.set_title('PID D4 (KP0.015 KI0.12 UFF0.1 UMAX0.3): sigue la rampa sin bloquear', loc='left', fontsize=11, color=INK)
a2.step(tc, [c[1] for c in ciclos], where='post', color=C[1]); a2.set_ylabel('u (freno)'); a2.set_xlabel('tiempo desde que arranca el PID [s]')
a2.axhline(.12, color=INK2, lw=1, ls=':'); a2.text(2.0, .125, 'inicio de contacto (u≈0,12)', color=INK2, fontsize=8)
a1.annotate('0,4 s sin marcas nuevas:\nla rueda bajó a menos de ~19 rpm', (2.75, 36), xytext=(1.95, 74), fontsize=8.5, color=INK, arrowprops=dict(arrowstyle='->', color=INK2))
a1.set_xlim(-.05, 3.05); fig.tight_layout(); fig.savefig(OUT+'05_pid_D4.png'); plt.close(fig)

# ---------- 6. Comparacion D1..D5 ----------
def rmse_vuelta(base):
    # Mismo calculo que el script del repo (comparar_finales.py), para que haya un solo numero.
    r = _CF.metricas(base+'.csv'); s = (r['tv'] >= .3) & (r['tv'] <= 3.0)
    return r['rmse_vuelta'], float(np.mean(r['vv'][s]-r['ref'](r['tv'][s])))


tabla = []
for nom in ['D4', 'D5', 'D3', 'D2', 'D1']:
    base = PID[nom]
    met = dict(re.findall(r'(\w+)=([-\w.]+)', evento(base, r'# PID_METRICAS.*')[0]))
    fin = evento(base, r'DETENIDO:(\w+)')[1]
    rv, sesgo = rmse_vuelta(base)
    tabla.append(dict(nombre=nom, kp=float(met['kp']), ki=float(met['ki']), uff=float(met['uff']), umax=float(met['umax']),
                      rmse_marca=float(met['rmse_rpm']), rmse_vuelta=rv, sesgo=sesgo, fin=fin))
fig, ax = plt.subplots(figsize=(7.5, 3.8))
y = np.arange(len(tabla))
bl = ['TIEMPO' not in r['fin'] for r in tabla]
ax.barh(y, [r['rmse_vuelta'] for r in tabla], height=.55, color=[('#f18a59' if b else C[0]) for b in bl])
for i, r in enumerate(tabla):
    ax.text(r['rmse_vuelta']+.15, i, f"{r['rmse_vuelta']:.1f} rpm · {'bloqueó la rueda' if bl[i] else 'completa'}", va='center', fontsize=9, color=INK)
ax.set_yticks(y, [f"{r['nombre']}  KP{r['kp']:g} KI{r['ki']:g} UFF{r['uff']:g} UMAX{r['umax']:g}" for r in tabla], fontsize=8.5)
ax.set_xlim(0, 12.5); ax.set_xlabel('RMSE de seguimiento, velocidad promediada por vuelta [rpm]'); ax.grid(axis='y', visible=False)
ax.set_title('Ajuste experimental del PID (rampa 73→40 rpm en 2,5 s)', loc='left', fontsize=11, color=INK)
ax.invert_yaxis()
fig.tight_layout(); fig.savefig(OUT+'06_comparacion_ganancias.png'); plt.close(fig)

# ---------- 7. Validacion en lazo cerrado (figura de identificar_auto.py) ----------
shutil.copy(_ID / 'validacion_lazo_cerrado.png', OUT + '07_validacion_lazo_cerrado.png')
shutil.copy(_ID / 'identificacion_auto.png', OUT + '09_identificacion_auto.png')
shutil.copy(_ID / 'polos_ceros_v40.png', OUT + '10_polos_ceros_simc_d4_viejas.png')

# SIMC de referencia con este modelo
simc_kc = tau/(K*(theta+theta)); simc_ti = min(tau, 8*theta)
json.dump(dict(estatico=[dict(U=e[0], us=int(e[1]), antes=round(e[2], 1), sostenida=round(e[3], 1)) for e in estatico],
               K_rpm=K_rpm, K=K, tau=tau, theta=theta, d=d, simc_kp=simc_kc, simc_ki=simc_kc/simc_ti,
               margenes={n: dict(pm=float(r['pm']), gm=float(r['gm']), gm_db=float(20*np.log10(r['gm'])), maxr=float(r['maxr']),
                                 cero=float(r['ceros'][0].real)) for n, r in res.items()},
               polo_planta=float(np.exp(-Ts/tau)), tabla=tabla), open(OUT+'resumen.json', 'w'), indent=1, default=float)

# ---------- 8. Repetibilidad de D4 ----------
fig, ax = plt.subplots(figsize=(7.5, 4))
rep_tab = []
for k, (nom, base) in enumerate(REP):
    t0_, ref_, ciclos_, m_, tv_, vv_ = pid_datos(base)
    s_ = (tv_ > -.2) & (tv_ < 3.05)
    ax.plot(tv_[s_], vv_[s_], color=C[k], label=nom)
    rv, sg = rmse_vuelta(base)
    fin = evento(base, r'DETENIDO:(\w+)')[1]
    rep_tab.append(dict(nombre=nom, rmse_vuelta=rv, sesgo=sg, fin=fin))
tt = np.linspace(0, 3, 100); ax.plot(tt, [ref(t) for t in tt], color=INK2, lw=1.5, ls='--', label='referencia')
ax.set_xlim(-.05, 3.05); ax.set_xlabel('tiempo desde que arranca el PID [s]'); ax.set_ylabel('velocidad [rpm] (promedio por vuelta)')
ax.set_title('Repetibilidad: 4 corridas de D4 con la misma configuración', loc='left', fontsize=11, color=INK)
ax.legend(fontsize=8.5, ncol=2); fig.tight_layout(); fig.savefig(OUT+'08_repetibilidad_D4.png'); plt.close(fig)
d = json.load(open(OUT+'resumen.json')); d['repetibilidad'] = rep_tab; json.dump(d, open(OUT+'resumen.json', 'w'), indent=1, default=float)
print('Figuras en', OUT)
