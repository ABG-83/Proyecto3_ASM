"""
disenar_controlador.py - Diseno del PID digital del banco de frenado (V3.6)
Responsable: Integrante C  (enunciado, seccion 2.4)

Pasos:
  1. Modelo identificado: modelo_planta.json (identificar_modelo.py).
     Si no existe, se detiene. No se sustituyen datos por una planta supuesta.
  2. Sintonia inicial SIMC (Skogestad, 2003). El retardo efectivo suma el
     retardo identificado, Ts/2 del retenedor y medio intervalo entre marcas,
     porque la velocidad solo se conoce al llegar cada marca.
  3. Discretizacion: planta con ZOH (retardo fraccionario exacto) y PID con
     Euler hacia atras, igual que control::PID en ControlCore.h.
  4. Polos y ceros del controlador y del lazo cerrado; margenes.
  5. Simulacion del ensayo real: motor sostenido, rampa w0 -> wmin, sensor de
     PPR marcas (la velocidad se retiene entre marcas), saturacion u<=0.75 y
     anti-windup identicos al firmware.

Instalar:  pip install control numpy scipy matplotlib
Uso:       python disenar_controlador.py [--modelo modelo_planta.json]
                                         [--wmin 30] [--rampa 3] [--w0 RPM]
Salidas: figuras de SIMULACION y ganancias candidatas, sin autorizacion fisica.
"""
import argparse
import json
import warnings
from pathlib import Path

import numpy as np
import control as ct
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.linalg import expm

# Los avisos numericos permanecen visibles para revisar el condicionamiento.

AQUI = Path(__file__).resolve().parent
FIGURAS = AQUI.parent.parent / "documentacion" / "paper" / "figuras"
TS = 0.020          # periodo del lazo [s] (TS_US en Banco.h)
TF = 0.05           # filtro derivativo [s] (control::PID::tf en ControlCore.h)
UMAX = 0.75         # maximo verificado del freno (HOLD_U_MAX en Banco.h)
PPR = 8             # marcas por vuelta


# ---------------------------------------------------------------- 1. Modelo
def cargar_modelo(ruta):
    """G(s) = dW/dU = -K e^(-L s) / ((tau s + 1)(tau_a s + 1))."""
    if not ruta.is_file():
        raise ValueError("Falta el modelo identificado; no se usa una planta predeterminada")
    m = json.loads(ruta.read_text(encoding="utf-8"))
    c = m.get("condiciones", {})
    valores = [float(m[k]) for k in ("K", "tau", "L")]
    if not np.isfinite(valores).all() or valores[0]<=0 or valores[1]<=0 or valores[2]<0:
        raise ValueError("Parametros de planta invalidos")
    pwm = c.get("pwm_durante_frenado")
    if not isinstance(pwm, int) or not 1<=pwm<=160:
        raise ValueError("El diseno sostenido requiere un modelo con PWM sostenido explicito")
    if c.get('ppr') != PPR or c.get('ts_ms') != TS*1000:
        raise ValueError('El diseno requiere condicion identificada PPR8 y Ts20 ms')
    resultado = dict(
        K=valores[0], tau=valores[1], L=valores[2], tau_a=float(m.get("tau_a", 0)),
        intervalo=float(m["intervalo_mediano_sensor_s"]),
        w0=float(c["w_inicial_media_rad_s"]), pwm=pwm,
    )
    if not np.isfinite([resultado[k] for k in ("tau_a","intervalo","w0")]).all() or resultado["tau_a"]<0 or resultado["intervalo"]<=0 or resultado["w0"]<=0:
        raise ValueError("Resolucion, velocidad o dinamica auxiliar invalida")
    return resultado, f"modelo identificado ({ruta.name}), PWM{pwm}; SOLO SIMULACION, sin autorizacion fisica"



def planta_s(m):
    """Planta con signo cambiado (Gp = -G): el freno es de accion inversa y
    e = w - r, asi que el lazo equivale a uno normal con ganancia positiva."""
    if m["tau_a"] > 1e-9:
        return ct.tf([m["K"]], [m["tau"] * m["tau_a"], m["tau"] + m["tau_a"], 1])
    return ct.tf([m["K"]], [m["tau"], 1])


# ------------------------------------------------------------- 2. Sintonia
def simc(m):
    theta = m["L"] + m["tau_a"] / 2 + TS / 2 + m["intervalo"] / 2   # retardo efectivo
    tau1 = m["tau"] + m["tau_a"] / 2
    tau_c = theta                                                   # SIMC: tau_c = theta
    kp = tau1 / (m["K"] * (tau_c + theta))
    ti = min(tau1, 4 * (tau_c + theta))
    casos = {
        "P": dict(kp=kp, ki=0.0, kd=0.0),
        "PI": dict(kp=kp, ki=kp / ti, kd=0.0),
    }
    if m["tau_a"] > 1e-9:                                           # SIMC PID (segundo orden)
        th2 = m["L"] + TS / 2 + m["intervalo"] / 2
        kc, t_i, t_d = m["tau"] / (m["K"] * 2 * th2), min(m["tau"], 8 * th2), m["tau_a"]
        kp2 = kc * (1 + t_d / t_i)
        casos["PID"] = dict(kp=kp2, ki=kp2 / (t_i + t_d), kd=kp2 * t_i * t_d / (t_i + t_d))
    return casos, theta


# --------------------------------------------------------- 3. Discretizacion
def c2d_zoh_retardo(G, ts, L):
    """ZOH exacto de G(s) con retardo de entrada L (puede ser fraccionario).

    L = l*Ts + tau', 0 <= tau' < Ts:
      x[k+1] = Phi x[k] + G0 u[k-l] + G1 u[k-l-1]
    G0 = int_0^{Ts-tau'} e^{As} ds B,  G1 = e^{A(Ts-tau')} int_0^{tau'} e^{As} ds B
    (Astrom y Wittenmark, Computer-Controlled Systems, cap. 2).
    """
    s = ct.ss(G)
    A, B, C, D = (np.atleast_2d(x) for x in (s.A, s.B, s.C, s.D))
    n = A.shape[0]
    l = int(np.floor(L / ts + 1e-9))
    tp = L - l * ts

    def integral(t):                      # (e^{At}, int_0^t e^{As} ds B)
        M = np.zeros((n + 1, n + 1))
        M[:n, :n], M[:n, n:] = A * t, B * t
        E = expm(M)
        return E[:n, :n], E[:n, n:]

    phi, _ = integral(ts)
    e_a, g0 = integral(ts - tp)
    _, i_tp = integral(tp)
    g1 = e_a @ i_tp

    q = l + 1                             # estado aumentado: [x, u[k-1], ..., u[k-l-1]]
    Az = np.zeros((n + q, n + q))
    Bz = np.zeros((n + q, 1))
    Az[:n, :n] = phi
    if l == 0:
        Bz[:n] = g0
        Az[:n, n] = g1[:, 0]
    else:
        Az[:n, n + l - 1] = g0[:, 0]
        Az[:n, n + l] = g1[:, 0]
    Bz[n] = 1.0
    for i in range(1, q):
        Az[n + i, n + i - 1] = 1.0
    Cz = np.hstack([C, np.zeros((1, q))])
    return ct.ss(Az, Bz, Cz, D, ts)


def controlador_z(g, ts=TS, tf=TF):
    """control::PID linealizado: C(z) = Kp + Ki Ts z/(z-1) + Kd (1-a)(z-1)/(Ts (z-a))."""
    a = tf / (tf + ts)
    z = ct.tf([1, 0], [1], ts)
    return g["kp"] + g["ki"] * ts * z / (z - 1) + g["kd"] * (1 - a) * (z - 1) / (ts * (z - a))


# ------------------------------------------------ 5. Simulacion del ensayo
def simular(g, m, w0, wmin, rampa, tfin=None):
    """Ensayo PID con motor sostenido: modelo identificado alrededor de w0,
    sensor de PPR marcas y el mismo PID, saturacion y anti-windup del firmware."""
    tfin = tfin or rampa + 2.0
    dt = 1e-3
    paso, nd = round(TS / dt), round(m["L"] / dt)
    cola = [0.0] * max(nd, 1)
    y = y2 = 0.0                              # caida de velocidad respecto a w0
    theta, marca, t_marca = 0.0, 2 * np.pi / PPR, 0.0
    w_med = w0                                # velocidad retenida entre marcas
    integ, deriv, w_ant, u = 0.0, 0.0, w0, 0.0
    a = TF / (TF + TS)
    T, R, W, WM, U = [], [], [], [], []
    for k in range(round(tfin / dt)):
        t = k * dt
        if k % paso == 0:                     # ---- control::PID::step (ControlCore.h)
            r = w0 - (w0 - wmin) * min(max(t / rampa, 0), 1) if w0 > wmin else w0
            e = w_med - r
            deriv = a * deriv + (1 - a) * (w_med - w_ant) / TS
            w_ant = w_med
            base = g["kp"] * e + g["kd"] * deriv
            nxt = min(max(integ + g["ki"] * e * TS, 0), UMAX)
            raw = base + nxt
            if (0 <= raw <= UMAX) or (raw > UMAX and e < 0) or (raw < 0 and e > 0):
                integ = nxt
            u = min(max(base + integ, 0), UMAX)
            T.append(t); R.append(r); W.append(max(w0 - y, 0)); WM.append(w_med); U.append(u)
        cola.append(u)                        # ---- planta identificada (retardo L)
        ud = cola.pop(0)
        if m["tau_a"] > 1e-9:
            y2 += dt * (ud - y2) / m["tau_a"]
            y += dt * (m["K"] * y2 - y) / m["tau"]
        else:
            y += dt * (m["K"] * ud - y) / m["tau"]
        w = max(w0 - y, 0.0)
        theta += w * dt                       # ---- sensor de marcas
        if theta >= marca:
            marca += 2 * np.pi / PPR
            if t_marca > 0:
                w_med = (2 * np.pi / PPR) / (t - t_marca)
            t_marca = t
    return tuple(np.array(x) for x in (T, R, W, WM, U))


# ------------------------------------------------------------------ main
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--modelo", type=Path, default=AQUI / "modelo_planta.json")
    p.add_argument("--w0", type=float, help="velocidad inicial en rpm (por defecto, la del ajuste)")
    p.add_argument("--wmin", type=float, default=30.0, help="velocidad final de la rampa en rpm")
    p.add_argument("--rampa", type=float, default=3.0, help="duracion de la rampa en s")
    args = p.parse_args()

    try:
        m, fuente = cargar_modelo(args.modelo)
        if not np.isfinite([args.wmin,args.rampa]).all() or args.wmin<30 or not .5<=args.rampa<=5:
            raise ValueError("Rampa o WMIN invalidos")
        if args.w0 is not None and (not np.isfinite(args.w0) or args.w0<=0):
            raise ValueError("W0 invalida")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.exit(1, f"Error: {exc}\n")
    print("SIMULACION: ganancias candidatas; revisar validacion independiente antes de cualquier prueba fisica.")
    print(f"Planta: {fuente}")
    print("  G(s) = -{K:.3f} e^(-{L:.3f}s) / (({tau:.3f}s+1)({tau_a:.3f}s+1))  [rad/s por unidad de u]".format(**m))
    print(f"  Polos: {-1/m['tau']:.3f} rad/s" + (f", {-1/m['tau_a']:.3f} rad/s" if m["tau_a"] > 1e-9 else "")
          + "; sin ceros finitos")
    if m["intervalo"]:
        print(f"  Intervalo mediano entre marcas: {1000*m['intervalo']:.0f} ms (la medicion es un promedio por intervalo)")

    casos, theta = simc(m)
    print(f"\nSintonia SIMC (retardo efectivo theta = {theta*1000:.0f} ms)")
    for nombre, g in casos.items():
        print(f"  {nombre:3s}: Kp = {g['kp']:.4f}, Ki = {g['ki']:.4f} 1/s, Kd = {g['kd']:.5f} s")

    Gz = c2d_zoh_retardo(planta_s(m), TS, m["L"])
    print(f"\nPolos de la planta discreta (Ts = {1000*TS:.0f} ms, sin contar el retardo): "
          f"{np.round(ct.poles(ct.c2d(planta_s(m), TS, 'zoh')), 4)}")

    FIGURAS.mkdir(parents=True, exist_ok=True)
    fig_pz, ejes = plt.subplots(1, len(casos), figsize=(4.6 * len(casos), 4.6))
    for eje, (nombre, g) in zip(np.atleast_1d(ejes), casos.items()):
        C = controlador_z(g)
        T = ct.feedback(ct.series(ct.ss(C), Gz), 1)
        p_c, z_c = ct.poles(C), ct.zeros(C)
        p_t, z_t = ct.poles(T), ct.zeros(T)
        gm, pm, _, wc = ct.margin(ct.series(ct.ss(C), Gz))
        print(f"\n{nombre}")
        print(f"  Controlador: polos {np.round(p_c, 4)}, ceros {np.round(z_c, 4)}")
        print(f"  |polo| maximo lazo cerrado: {np.max(np.abs(p_t)):.4f} -> "
              f"{'estable' if np.all(np.abs(p_t) < 1) else 'INESTABLE'}")
        print(f"  Margen de ganancia: {gm:.2f} ({20*np.log10(gm):.1f} dB), margen de fase: {pm:.1f} grados")
        th = np.linspace(0, 2 * np.pi, 400)
        eje.plot(np.cos(th), np.sin(th), "k:", lw=0.8)
        eje.plot(p_t.real, p_t.imag, "x", label="polos lazo cerrado")
        eje.plot(z_t.real, z_t.imag, "o", mfc="none", label="ceros lazo cerrado")
        eje.plot(p_c.real, p_c.imag, "s", mfc="none", label="polos controlador")
        fuera = z_t[np.abs(z_t) > 1.3]
        if fuera.size:
            eje.annotate("cero en z = " + ", ".join(f"{c.real:.1f}" for c in fuera), xy=(-1.28, -1.2), fontsize=8)
        eje.set_xlim(-1.3, 1.3); eje.set_ylim(-1.3, 1.3); eje.set_aspect("equal"); eje.grid(True)
        eje.set_title(f"SIMULACION: plano z ({nombre})"); eje.set_xlabel("Re"); eje.set_ylabel("Im")
    fig_pz.legend(*np.atleast_1d(ejes)[0].get_legend_handles_labels(), loc="lower center", ncol=3, fontsize=8)
    fig_pz.tight_layout(rect=(0, 0.08, 1, 1))
    fig_pz.savefig(FIGURAS / "polos_ceros_z.png", dpi=200)

    # Rampa alcanzable con el freno contra el motor (linealizacion local).
    w0 = args.w0 * 2 * np.pi / 60 if args.w0 else (m["w0"] or 6.0)
    wmin = args.wmin * 2 * np.pi / 60
    w_tope = w0 - m["K"] * UMAX
    print(f"\nEnsayo: w0 = {w0*60/(2*np.pi):.1f} rpm -> wmin = {args.wmin:.1f} rpm en {args.rampa:.1f} s")
    print(f"  Con u = {UMAX} la velocidad estable seria ~{max(w_tope,0)*60/(2*np.pi):.1f} rpm")
    if wmin < w_tope:
        print("  AVISO: WMIN no es alcanzable con el freno contra el motor; subir WMIN o bajar MPWM.")

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7, 5.5), sharex=True)
    for nombre, g in casos.items():
        t, r, w, wm, u = simular(g, m, w0, wmin, args.rampa)
        rpm = 60 / (2 * np.pi)
        activo = t <= args.rampa + 1.0
        rmse = np.sqrt(np.mean((w[activo] - r[activo]) ** 2))
        print(f"  {nombre}: RMSE = {rmse*rpm:.2f} rpm ({rmse:.3f} rad/s), saturado {100*np.mean(u >= UMAX):.0f} % del tiempo")
        ax1.plot(t, w * rpm, label=f"$\\omega$ {nombre}")
        ax2.step(t, u, where="post", label=f"u {nombre}")
    ax1.plot(t, r * rpm, "k--", label="referencia")
    ax1.set_ylabel("velocidad [rpm]"); ax1.grid(True); ax1.legend()
    ax2.set_ylabel("u"); ax2.set_xlabel("t [s]"); ax2.set_ylim(-0.05, 1.0); ax2.grid(True); ax2.legend()
    fig.suptitle("SIMULACION; no es validacion experimental")
    fig.tight_layout()
    fig.savefig(FIGURAS / "simulacion_rampa.png", dpi=200)

    print("\nNo se generan comandos para actuadores. El firmware candidato mantiene PID fisico bloqueado.")
    print(f"\nFiguras guardadas en {FIGURAS}")


if __name__ == "__main__":
    main()
