"""Offline regressions: synthetic cases are not experimental measurements."""
import copy
import io
import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import quad

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/python'))
import capturar as cap
import analisis_cierre_v36 as ac
import simular_controladores_v36 as sc
from leer_ensayo import validar_integridad,leer_ensayo


@pytest.mark.parametrize('estado',list(cap.EstadoSesion))
@pytest.mark.parametrize('orden',['PILOTO',' OA ','PID','COAST','TESTMOTOR','TESTFRENO','K'])
def test_capture_start_guard_prevents_second_motion_command(estado,orden):
    s=cap.SesionCaptura(estado=estado)
    assert cap.permitir_orden(orden,s)==(estado==cap.EstadoSesion.ESPERA)
    s.arranque_enviado=True
    assert not cap.permitir_orden(orden,s)
    assert cap.permitir_orden('S',s) and cap.permitir_orden('SALIR',s) and cap.permitir_orden('?',s)


def test_extra_start_after_finish_preserves_first_csv():
    s=cap.SesionCaptura();f=io.StringIO()
    for l in ('# INICIO modo=PILOTO','# FIN modo=PILOTO perdidas=0'):cap.guardar_linea(l,f,s)
    original=f.getvalue()
    with pytest.raises(cap.EnsayoAdicional,match='archivo distinto'):
        cap.guardar_linea('# INICIO modo=PILOTO',f,s)
    assert f.getvalue()==original and s.estado==cap.EstadoSesion.FINALIZADA


def test_receiver_extra_start_closes_cleanly_and_sends_stop(tmp_path,monkeypatch,capsys):
    # Replay one complete known real capture plus unsolicited second start.
    lines=(ac.NEW/ac.R1).read_bytes().splitlines(keepends=True)
    lines.append(b'# INICIO modo=PILOTO\n')
    class Port:
        sent=[]
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def readline(self):
            if lines:return lines.pop(0)
            raise AssertionError('receiver should close at the second start')
        def write(self,b):self.sent.append(b)
        def flush(self):pass
    port=Port();monkeypatch.setitem(sys.modules,'serial',types.SimpleNamespace(Serial=lambda:port))
    monkeypatch.setattr(cap.threading,'Thread',lambda **k:types.SimpleNamespace(start=lambda:None))
    monkeypatch.setattr(cap.time,'sleep',lambda _:None)
    path=tmp_path/'first.csv';monkeypatch.setattr(sys,'argv',['capture','--port','MOCK','--salida',str(path)])
    cap.main()
    samples,events=leer_ensayo(path);validar_integridad(samples,events)
    assert len(samples)==106 and sum(e.startswith('# INICIO ') for e in events)==1
    assert '# CAPTURA_INCOMPLETA' not in path.read_text()
    assert path.with_suffix('.txt').read_text().count('# INICIO modo=PILOTO')==2
    assert port.sent==[b'S\n'] and 'Primer ensayo conservado' in capsys.readouterr().out


def test_receiver_blocks_queued_duplicate_start_before_serial_write(tmp_path,monkeypatch):
    class Port:
        sent=[]
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def readline(self):raise AssertionError('SALIR closes before receiving')
        def write(self,b):self.sent.append(b)
        def flush(self):pass
    port=Port();inputs=iter(['PILOTO','PILOTO','SALIR'])
    monkeypatch.setitem(sys.modules,'serial',types.SimpleNamespace(Serial=lambda:port))
    monkeypatch.setattr('builtins.input',lambda:next(inputs))
    monkeypatch.setattr(cap.threading,'Thread',lambda target,**k:types.SimpleNamespace(start=target))
    monkeypatch.setattr(cap.time,'sleep',lambda _:None)
    path=tmp_path/'waiting.csv';monkeypatch.setattr(sys,'argv',['capture','--port','MOCK','--salida',str(path)])
    cap.main()
    assert port.sent==[b'PILOTO\n',b'S\n']
    raw=path.with_suffix('.txt').read_text()
    assert '# ORDEN_RECHAZADA archivo_unico PILOTO' in raw
    assert raw.count('# ENVIADO PILOTO')==1
    assert '# CAPTURA_INCOMPLETA' in path.read_text()


def test_new_capture_counts_and_short_transition_evidence():
    _,r1=ac.resumen_captura(ac.NEW/ac.R1);_,r2=ac.resumen_captura(ac.NEW/ac.R2)
    assert (r1['filas'],r2['filas'])==(106,113)
    assert r1['conteos_fisicos']==dict(antes=18,despues=6)
    assert r2['conteos_fisicos']==dict(antes=17,despues=6)
    assert r2['auditor_original']['intervalos_despues']==5 and len(r2['recuperados'])==1
    assert r1['cortos_warm_final']==0 and r2['cortos_warm_final']==6
    assert r1['minimo_post_rpm']==pytest.approx(38.461538,abs=1e-5)
    assert r2['minimo_post_rpm']==pytest.approx(31.25,abs=1e-8)


@pytest.mark.parametrize('tau,L',[(.2,0.),(.05,.12),(2.,.3)])
def test_recovery_interval_average_against_independent_quadrature(tau,L):
    a=np.array([-.2,0,.1,.3,.8]);b=a+.12
    expected=[quad(lambda t:((t-L)/tau)*np.exp(-(t-L)/tau) if t>L else 0,x,y,
                   points=[L] if x<L<y else None)[0]/(y-x) for x,y in zip(a,b)]
    np.testing.assert_allclose(ac.promedio_recuperacion(a,b,tau,L),expected,atol=1e-10)


@pytest.mark.parametrize('tipo,D',[('M7',0.),('M8',3.)])
def test_recovery_identification_and_prediction_isolation(tipo,D):
    a=np.arange(-2,4,.08);b=a+.08;u=.25
    w=7.2-.04*(a+b)/2-u*(20*ac.promedio_recuperacion(a,b,.3,.12)+D*ac.cm.forma(a,b,.3,.12))
    e=(a,b,w,u);p=ac.ajustar_recuperacion([e],tipo)
    assert p['A']==pytest.approx(20,rel=1e-4) and p['D']==pytest.approx(D,abs=1e-4)
    assert p['tau']==pytest.approx(.3,abs=1e-5) and p['L']==pytest.approx(.12,abs=1e-5)
    assert not p['validado']
    changed=w.copy();changed[a>=0]+=3
    np.testing.assert_allclose(ac.predecir(p,(a,b,changed,u)),ac.predecir(p,e))
    with pytest.raises(ValueError,match='U0.25'):ac.predecir(p,(a,b,w,.5))


def test_unilateral_control_and_antiwindup_release():
    g=dict(kp=1.,ki=1.,kd=0.);state=(0.,0.,sc.W0)
    for _ in range(100):
        u,state=sc.paso_control(sc.W0,0.,g,state)
        assert u==sc.UMAX
    assert state[0]==0.  # no integration against upper saturation
    u,state=sc.paso_control(1.,5.,g,(.2,0.,1.))
    assert u==0. and state[0]==.2  # freezes while negative error drives further below zero
    u,state=sc.paso_control(1.,1.1,g,(.2,0.,1.))
    assert 0<u<.1 and state[0]<.2  # unwinds once unsaturated
    u,state=sc.paso_control(1.,5.,g,(0.,0.,1.))
    assert u==0. and state[0]==0.


def test_derivative_has_no_reference_kick():
    g=dict(kp=0.,ki=0.,kd=.01)
    u,state=sc.paso_control(sc.W0,sc.W0-1,g,(0.,0.,sc.W0))
    assert u==0 and state[1]==0


def test_asynchronous_sensor_does_not_update_every_control_tick():
    p=dict(tipo='FOPDT',K=8.,tau=.4,L=.12)
    x=sc.simular(p,'OA_U0',tfin=16)
    s=x['series'];w=np.array(s['w_medida'])
    assert x['metricas']['actualizaciones_sensor']<len(s['t'])/2
    assert np.count_nonzero(np.diff(w)==0)>len(w)/2
    np.testing.assert_allclose(s['w'],sc.W0,atol=1e-12)
    assert set(s['u'])=={0.}


def test_simulated_fopdt_step_matches_analytic_solution(monkeypatch):
    monkeypatch.setattr(sc,'referencia',lambda t,inalcanzable=False:sc.W0-1.)
    p=dict(tipo='FOPDT',K=8.,tau=.4,L=.12)
    x=sc.simular(p,'OA_FF');t=np.array(x['series']['t'])
    expected=sc.W0-(1-np.exp(-np.maximum(t-.12,0)/.4))
    np.testing.assert_allclose(x['series']['w'],expected,atol=1e-10)


def test_unreachable_higher_speed_remains_unreachable():
    p=dict(tipo='FOPDT',K=8.,tau=.4,L=.12)
    x=sc.simular(p,'PI',sc.ganancias()[0]['PI'],inalcanzable=True)
    assert x['metricas']['asentamiento_2pct_s'] is None
    assert max(x['series']['u'])==0.
    assert x['metricas']['error_final']==pytest.approx(-.5,abs=1e-10)


def test_control_metrics_have_analytic_integrals_and_no_false_settling():
    t=np.linspace(0,16,16001);r=np.full(t.shape,sc.W0-1);w=np.full(t.shape,sc.W0)
    m=sc.metricas_control(t,r,w,np.zeros(t.shape))
    assert m['rmse']==pytest.approx(1) and m['IAE']==pytest.approx(15)
    assert m['ISE']==pytest.approx(15) and m['ITAE']==pytest.approx(112.5)
    assert m['asentamiento_2pct_s'] is None and m['sobreimpulso_frenado_pct']==0


def test_closed_loop_nominal_stability_and_zero_dc_internal_limit():
    g=sc.ganancias()[0]['PI']
    normal=sc.analisis_lineal(dict(tipo='FOPDT',K=8.,tau=.4,L=.12),g)
    washout=sc.analisis_lineal(dict(tipo='recuperacion',D=0.,A=16.,tau=.3,L=.12),g)
    assert normal['estable_sustituto'] and normal['max_modulo_polo']<1
    assert not washout['estable_sustituto'] and washout['max_modulo_polo']==pytest.approx(1,abs=1e-7)


def test_delivered_cohorts_and_hypothetical_simulation_are_separate():
    r=json.loads((ac.OUT/'reevaluacion_modelos.json').read_text(encoding='utf-8'))
    s=json.loads((ac.OUT/'simulacion_controladores.json').read_text(encoding='utf-8'))
    assert sum(len(x) for x in r['cohortes']['antes'].values())==4
    assert r['cohortes']['despues']['identificacion']==[ac.R1]
    assert r['cohortes']['despues']['seleccion']==[ac.R2]
    assert r['testmotor']['filas']==89 and len(r['testmotor']['grupos_validos'])==6
    assert r['testmotor']['media_rpm']==pytest.approx(78.4966666667,abs=1e-8)
    assert not r['testmotor']['es_control_U0_equivalente'] and r['testmotor']['servo_us']==[1200]
    assert r['capturas'][1]['cortos_consulta_final']==8
    assert not r['validado'] and not s['ganancias_fisicas_autorizadas']
    assert s['simulacion_exploratoria'] and not s['parametros_experimentales']
    assert len(s['metricas'])==300 and len(s['plantas'])==30
    assert all(not p['validado'] for p in r['parametros'].values())
    for name,digest in json.loads((ac.OUT/'manifest_originales.json').read_text(encoding='utf-8')).items():
        import hashlib
        assert hashlib.sha256((ac.ROOT/name).read_bytes()).hexdigest()==digest
