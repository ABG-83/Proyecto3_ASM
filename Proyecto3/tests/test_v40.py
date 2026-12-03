"""Pruebas V4.0: scripts de los puntos extra y de los experimentos finales.

Usan los datos reales del 03/12/2026 (datos/validacion_seguridad) y, si hay g++,
el simulador de escritorio que ejecuta el firmware real (tests/simulador).
Ninguna prueba abre un puerto serie ni mueve el banco.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts' / 'python'))

import banco_datos as B          # noqa: E402
import capturar_lote as CL       # noqa: E402
import comparar_finales as CF    # noqa: E402
import disenar_v40 as DV         # noqa: E402
import identificar_auto as IA    # noqa: E402

D = ROOT / 'datos' / 'validacion_seguridad'
OA = [D / f'v39_pidexp_diagnostico_20261203_{h}.csv' for h in ('021403', '021423', '021505', '021537')]
PID = [D / 'v39_pidexp_diagnostico_20261203_023018.csv', D / 'D420261203_023748.csv']


def test_geometria_quita_el_ruido_de_las_marcas():
    ms = B.marcas(OA[0]); cfg = B.configuracion(OA[0])
    g = B.geometria(ms, cfg['t_freno'])
    assert g is not None and abs(g.sum() - 1) < 1e-9 and g.min() > .08 and g.max() < .17
    t, sin = B.rpm_corregida(ms, None); _, con = B.rpm_corregida(ms, g)
    sel = (t > 3) & (t < cfg['t_freno'])
    assert np.std(con[sel]) < .25 * np.std(sin[sel])          # medido: 6,65 -> 0,34 rpm


def test_identificacion_semiautomatica_y_validacion(tmp_path):
    IA.main([*map(str, OA), '--pid', *map(str, PID), '--salida', str(tmp_path), '--sin-graficas'])
    M = json.loads((tmp_path / 'modelo_auto.json').read_text(encoding='utf-8'))
    assert 10 < M['K_rad_s_por_u'] < 60 and .05 < M['tau_s'] < 1 and 0 <= M['theta_s'] < .5
    assert M['ceros_s'] == [] and abs(M['polo_z'] - np.exp(-.02 / M['tau_s'])) < 1e-9
    assert len(M['validacion_dejar_uno_fuera']) == 4
    assert all(v['rmse'] < 10 for v in M['validacion_dejar_uno_fuera'])
    # El modelo armado SOLO con lazo abierto predice el lazo cerrado (promedio por vuelta) con pocos rpm.
    assert all(v['rmse_vuelta_rpm'] < 4 for v in M['validacion_lazo_cerrado'])
    assert (tmp_path / 'informe_identificacion.md').read_text(encoding='utf-8').count('|') > 20


def test_diseno_margenes_y_extras(tmp_path):
    IA.main([*map(str, OA), '--salida', str(tmp_path), '--sin-graficas'])
    DV.main([str(tmp_path / 'modelo_auto.json')])
    d = json.loads((tmp_path / 'diseno.json').read_text())
    D4, V = d['juegos']['D4 (banco)'], d['juegos']['Viejas (bloqueaban)']
    assert D4['estable'] and D4['mf_grados'] > V['mf_grados'] + 10     # las viejas casi sin margen
    assert d['ts']['20']['mf_grados'] > d['ts']['200']['mf_grados'] + 20
    assert abs(D4['cero_pi'] - .015 / (.015 + .12 * .02)) < 1e-9


def test_comparacion_final_oa_vs_pid(tmp_path):
    CF.main(['--grupo', 'OA', str(OA[2]), str(OA[3]), '--grupo', 'PID', *map(str, PID), '--salida', str(tmp_path)])
    txt = (tmp_path / 'comparacion_finales.md').read_text(encoding='utf-8')
    assert 'Por qué frenar más rápido no demuestra un mejor ABS' in txt
    oa = [CF.metricas(f) for f in OA[2:]]; pid = [CF.metricas(f) for f in PID]
    assert np.mean([r['rmse_vuelta'] for r in pid]) < np.mean([r['rmse_vuelta'] for r in oa])
    assert all(r['modo'] == 'PID' for r in pid) and all(r['modo'] == 'OA' for r in oa)


def test_plan_de_lote():
    plan = CL.leer_plan('''
        # comentario
        COMUN: PPR8 LIBRE0 FRENO3000 SOSTEN1 PIDEXP1
        oa x3: U0.27 ABS0 -> OA
        pid: KP0.015 KI0.12 -> PID
    ''')
    assert [(c.nombre, c.repeticiones, c.arranque) for c in plan] == [('oa', 3, 'OA'), ('pid', 1, 'PID')]
    assert plan[1].comun[-1] == 'PIDEXP1'
    with pytest.raises(ValueError):
        CL.leer_plan('mal: U0.2 PID -> OA')          # una orden de configuracion no puede arrancar
    with pytest.raises(ValueError):
        CL.leer_plan('x: U0.2 -> BORRAR')


class SerialSimulado:
    """Puerto serie falso: el simulador ejecuta el firmware real; cada readline avanza 20 ms."""

    def __init__(self, exe, env):
        self.p = subprocess.Popen([exe, '--interactivo'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, text=True)
        self.cola = []; self.t = 0.0

    def write(self, b):
        self.p.stdin.write(b.decode()); self.p.stdin.flush()

    def readline(self):
        if not self.cola:
            self.p.stdin.write('@wait20\n'); self.p.stdin.flush(); self.t += .02
            while True:
                l = self.p.stdout.readline()
                if not l or l.strip() == '@@ok':
                    break
                self.cola.append(l)
        return self.cola.pop(0).encode() if self.cola else b''

    def reloj(self):
        return self.t

    def cerrar(self):
        self.p.stdin.close(); self.p.wait(timeout=10)


@pytest.mark.skipif(shutil.which('g++') is None, reason='sin compilador C++')
def test_lote_contra_simulador_y_antibloqueo(tmp_path):
    exe = tmp_path / 'simulador'
    subprocess.run(['g++', '-std=c++17', '-O1', f'-I{ROOT}/tests/simulador/stubs_sim', f'-I{ROOT}/firmware/BancoFrenado',
                    str(ROOT / 'tests' / 'simulador' / 'simulador_banco.cpp'), '-o', str(exe)], check=True)
    env = dict(os.environ, FRENO_REAL='1', SEED='1', FFRAC='0')
    s = SerialSimulado(str(exe), env)
    plan = CL.leer_plan('''
        COMUN: PPR8 LIBRE0 FRENO3000 SOSTEN1 PIDEXP1 KD0 MPWM110 RAMPA2.5 WMIN40
        oa_u027_abs0: U0.27 ABS0 -> OA
        oa_u027_abs1: U0.27 ABS1 -> OA
        rechazada: TS50 -> PID
    ''')
    res = CL.ejecutar(plan, s, tmp_path, sin_confirmar=True, pausa=0, timeout=25, reloj=s.reloj)
    s.cerrar()
    estados = {n: e for n, e, _ in res}
    assert estados == {'oa_u027_abs0_r1.csv': 'ok', 'oa_u027_abs1_r1.csv': 'ok', 'rechazada_r1.csv': 'rechazada'}
    sin = B.configuracion(tmp_path / 'oa_u027_abs0_r1.csv'); con = B.configuracion(tmp_path / 'oa_u027_abs1_r1.csv')
    assert 'SIN_PULSOS' in sin['fin'] or 'BAJA_VELOCIDAD' in sin['fin']        # sin antibloqueo la rueda se bloquea
    assert con['fin'] == 'TIEMPO_FRENO' and con['antibloqueo_n'] >= 1            # con antibloqueo termina girando
    assert 'TS_INVALIDO' in (tmp_path / 'rechazada_r1.txt').read_text(encoding='utf-8')
    assert '# ENVIADO PID\n' not in (tmp_path / 'rechazada_r1.txt').read_text(encoding='utf-8')   # nunca arranco


def test_generar_graficas_reproduce_las_figuras(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'python' / 'generar_graficas.py'), '--salida', str(tmp_path)],
                       capture_output=True, text=True, env=dict(os.environ, MPLBACKEND='Agg'))
    assert r.returncode == 0, r.stderr[-2000:]
    figs = sorted(p.name for p in tmp_path.glob('*.png'))
    assert len(figs) == 10 and figs[0].startswith('01_') and figs[-1].startswith('10_')
    R = json.loads((tmp_path / 'resumen.json').read_text())
    assert R['d'] == round(R['theta'] / .02) and len(R['repetibilidad']) == 4
