"""Resumen y grafica de ensayos del PID experimental V3.7 (PIDEXP1).

Uso:
    python analizar_pid_exp.py datos/ajuste/brutos/pidexp_*.csv
    python analizar_pid_exp.py archivo.csv --sin-grafica

Lee las lineas '# PID_CICLO', '# PID_SOSTENIDO_INICIO' y '# PID_METRICAS'
del CSV y de su TXT hermano (si existe). Imprime una tabla para comparar
ganancias y guarda una figura <archivo>_pid.png con ref vs velocidad y u.
No valida la planta: solo resume lo que el firmware registro.
"""
import argparse
import math
import re
import sys
from pathlib import Path

RPM = 60 / (2 * math.pi)
CLAVE = re.compile(r"(\w+)=([-+0-9.eEnaNinf]+)")


def campos(linea):
    out = {}
    for k, v in CLAVE.findall(linea):
        try:
            out[k] = float(v)
        except ValueError:
            pass
    return out


def leer(ruta):
    ruta = Path(ruta)
    lineas = []
    for p in (ruta, ruta.with_suffix(".txt")):
        if p.exists():
            lineas += p.read_text(encoding="utf-8", errors="replace").splitlines()
    ciclos, inicio, metricas, fin = {}, {}, {}, ""
    abs_n = sum(1 for l in set(lineas) if l.startswith("# ANTIBLOQUEO_LIBERA"))
    for l in lineas:
        if l.startswith("# PID_CICLO"):
            c = campos(l)
            ciclos[int(c["t_us"])] = c          # dict: CSV y TXT pueden repetir lineas
        elif l.startswith("# PID_SOSTENIDO_INICIO"):
            inicio = campos(l)
        elif l.startswith("# PID_METRICAS"):
            metricas = campos(l)
        elif l.startswith("# DETENIDO:"):
            fin = l.split(":", 1)[1].strip()
    filas = [ciclos[k] for k in sorted(ciclos)]
    metricas["antibloqueo_n"] = abs_n
    return filas, inicio, metricas, fin


def resumen(nombre, filas, inicio, metricas, fin):
    if not filas:
        return f"{nombre}: sin lineas PID_CICLO (¿se corrio PID con PIDEXP1?) fin={fin}"
    e = [(f["w_usada"] - f["ref"]) * RPM for f in filas]
    rmse = math.sqrt(sum(x * x for x in e) / len(e))
    g = lambda d, k, fmt="{:.3f}": fmt.format(d[k]) if k in d else "?"
    return (f"{nombre}: kp={g(inicio,'kp')} ki={g(inicio,'ki')} kd={g(inicio,'kd')} "
            f"uff={g(inicio,'uff',' {:.2f}')} umax={g(inicio,'umax','{:.2f}')} mpwm={g(inicio,'mpwm','{:.0f}')} "
            f"| ciclos={len(filas)} rmse={rmse:.1f} rpm max|e|={max(abs(x) for x in e):.1f} rpm "
            f"u_media={sum(f['u'] for f in filas)/len(filas):.2f} "
            f"sat={g(metricas,'saturado_pct','{:.0f}')}% antibloqueo={metricas.get('antibloqueo_n', 0)} fin={fin or '?'}")


def graficar(ruta, filas):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t0 = filas[0]["t_us"]
    t = [(f["t_us"] - t0) / 1e6 for f in filas]
    fig, (a, b) = plt.subplots(2, 1, sharex=True, figsize=(7, 5))
    a.step(t, [f["ref"] * RPM for f in filas], where="post", label="referencia (rampa)")
    a.step(t, [f["w_usada"] * RPM for f in filas], where="post", label="velocidad usada por el PID")
    a.set_ylabel("rpm"); a.legend(); a.grid(alpha=.3)
    b.step(t, [f["u"] for f in filas], where="post", color="C3")
    b.set_ylabel("u (freno)"); b.set_xlabel("tiempo desde inicio del PID [s]"); b.grid(alpha=.3)
    fig.suptitle(Path(ruta).stem)
    fig.tight_layout()
    salida = Path(ruta).with_name(Path(ruta).stem + "_pid.png")
    fig.savefig(salida, dpi=130)
    plt.close(fig)
    return salida


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("archivos", nargs="+")
    ap.add_argument("--sin-grafica", action="store_true")
    a = ap.parse_args(argv)
    for ruta in a.archivos:
        filas, inicio, metricas, fin = leer(ruta)
        print(resumen(Path(ruta).name, filas, inicio, metricas, fin))
        if filas and not a.sin_grafica:
            print("  figura:", graficar(ruta, filas))
    return 0


if __name__ == "__main__":
    sys.exit(main())
