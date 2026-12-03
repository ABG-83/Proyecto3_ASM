"""Synthetic software cases; none of these results are physical measurements."""
import csv
import io
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/python'))
from capturar import guardar_linea, SesionCaptura, EstadoSesion
from leer_ensayo import (ENCABEZADO_FIRMWARE as HEADER, leer_ensayo,
                         validar_integridad, reconocer_firmware)
from identificar_modelo import preparar_ensayo, ajustar, escalon_promedio
from disenar_controlador import cargar_modelo
from auditar_captura import auditar
import validar_modelo
import identificar_modelo


def row(t, state='WARM', count=1, u=0, pwm=110, valid=1, bound=0, period=100000):
    w = 2*np.pi/(8*period/1e6) if valid else float('nan')
    return [str(x) for x in [t//1000,0,w,w,u,w*60/(2*np.pi),count,period,
        1 if valid else 0,0,valid,bound,pwm,1262 if u else 1225,state,'PILOTO',
        0,0,100,0,t,0,8]]


@pytest.fixture
def capture(tmp_path):
    rows = [row(0,'SETTLE',0,pwm=0,valid=0)]
    rows += [row(t, 'ACTIVE' if t>=1000000 else 'WARM', i,
                 u=.25 if t>=1000000 else 0)
             for i,t in enumerate(range(100000,2000000,100000),1)]
    rows += [row(2000000,'RELEASE',19,pwm=0,valid=0)]
    path = tmp_path/'oa.csv'
    def save(events=None):
        with path.open('w',newline='',encoding='utf-8') as out:
            out.write('# INICIO modo=PILOTO PPR=8\n')
            csv.writer(out).writerow(HEADER)
            csv.writer(out).writerows(rows)
            out.write('# ESCALON t_us=1000000 u=.25\n# FIN modo=PILOTO perdidas=0\n')
            if events:
                out.write(events+'\n')
        return path
    return rows,save


def test_header_recovery_reader_and_capture(capture):
    rows,save=capture
    path=save()
    original=path.read_text()
    path.write_text(original.replace(','.join(HEADER)+'\n',''),encoding='utf-8')
    samples,events=leer_ensayo(path)
    assert len(samples)==len(rows)
    assert any('ENCABEZADO_RECUPERADO' in e for e in events)
    validar_integridad(samples,events)
    out=io.StringIO()
    session=guardar_linea('# INICIO modo=PILOTO',out,None)
    guardar_linea(','.join(rows[0]),out,session)
    assert session.encabezado==HEADER and 'ENCABEZADO_RECUPERADO' in out.getvalue()
    assert len(list(csv.reader(out.getvalue().splitlines()))[-1])==23


def test_ambiguous_header_and_invalid_rows_rejected(capture):
    rows,save=capture
    bad=rows[1].copy();bad[14]='unknown'
    assert not reconocer_firmware(bad)
    out=io.StringIO();session=guardar_linea('# INICIO modo=PILOTO',out,None)
    guardar_linea(','.join(bad),out,session)
    assert session.encabezado is None
    assert '# FILA_INVALIDA' in out.getvalue()
    out=io.StringIO();bad_time=rows[1].copy();bad_time[0]='-100'
    session=guardar_linea('# INICIO modo=PILOTO',out,None)
    guardar_linea(','.join(bad_time),out,session)
    assert '# FILA_INVALIDA' in out.getvalue()
    rows[1]=bad
    with pytest.raises(ValueError,match='estado o modo'):
        leer_ensayo(save())


def test_partial_row_and_duplicate_header_rejected(capture):
    rows,save=capture
    path=save();path.write_text(path.read_text()+','.join(rows[1][:10]))
    with pytest.raises(ValueError,match='columnas'):
        leer_ensayo(path)
    path=save();path.write_text(path.read_text()+','.join(HEADER))
    with pytest.raises(ValueError):
        leer_ensayo(path)


def test_complete_intervals_and_no_speed_bounds(capture):
    rows,save=capture
    a,b,w,u=preparar_ensayo(save(),.25)
    assert np.count_nonzero(b<=0)==8
    assert np.count_nonzero(a>=0)==9
    assert not np.any((a<0)&(b>0)) and u==.25
    rows[13][11]='1'  # bound flag: must remove this observation
    a,b,w,u=preparar_ensayo(save(),.25)
    assert np.count_nonzero(a>=0)==8


def test_capture_audit_counts_intervals(capture):
    _,save=capture
    report=auditar(save())
    assert report['apta_para_identificacion'] is True
    assert (report['intervalos_antes'],report['intervalos_despues'])==(8,9)


def test_record_sequence_detects_silent_loss(capture):
    rows,save=capture;path=save()
    m,events=leer_ensayo(path)
    events=[e.replace('PPR=8','PPR=8 secuencias=1') for e in events]
    events=[e+f' filas={len(m)}' if e.startswith('# FIN ') else e for e in events]
    events += [f'# FILA seq={n}' for n in range(1,len(m)+1)]
    validar_integridad(m,events)
    with pytest.raises(ValueError,match='secuencia'):
        validar_integridad(m,[e for e in events if e!='# FILA seq=8'])
    with pytest.raises(ValueError,match='secuencia'):
        validar_integridad(m[:-1],events)


@pytest.mark.parametrize('event', ['# PARADA:USUARIO','# ERROR_PWM_SERVO:-1',
    '# LOG_USB_PERDIDO total=1','# DETENIDO:SIN_PULSOS_CON_MOTOR',
    '# FILA_INVALIDA 1,2','# CAPTURA_INCOMPLETA','# FIN modo=PILOTO perdidas=1'])
def test_fault_events_invalidate_identification(capture,event):
    _,save=capture
    with pytest.raises(ValueError):
        preparar_ensayo(save(event),.25)


@pytest.mark.parametrize('column', [16,17,19])
def test_sensor_and_queue_counters_invalidate_identification(capture,column):
    rows,save=capture;rows[8][column]='1'
    with pytest.raises(ValueError,match='huecos, descartes, perdidas'):
        preparar_ensayo(save(),.25)


def test_missing_start_finish_and_step_are_rejected(capture):
    _,save=capture
    for marker in ['# INICIO','# FIN','# ESCALON']:
        path=save();path.write_text('\n'.join(l for l in path.read_text().splitlines() if not l.startswith(marker)))
        with pytest.raises(ValueError):
            preparar_ensayo(path,.25)


def test_missing_pulse_and_time_hole_are_rejected(capture):
    rows,save=capture;rows.pop(6)
    with pytest.raises(ValueError,match='pulsos no registrados'):
        preparar_ensayo(save(),.25)


def test_time_hole_is_rejected(capture):
    rows,save=capture
    for r in rows[10:]:
        r[0]=str(int(r[0])+300);r[20]=str(int(r[20])+300000)
    with pytest.raises(ValueError,match='hueco temporal'):
        preparar_ensayo(save(),.25)


def test_capture_reassembles_fragments_preserves_tail_and_only_sends_stop(tmp_path,monkeypatch):
    import types
    import capturar
    chunks=[b'# INICIO modo=PILOTO\n', ','.join(HEADER).encode()+b'\n',
            ','.join(row(100000)).encode()[:20], ','.join(row(100000)).encode()[20:]+b'\n', b'999,0.00']
    class Port:
        sent=[]
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def readline(self):
            if chunks:return chunks.pop(0)
            raise KeyboardInterrupt
        def write(self,data):self.sent.append(data)
        def flush(self):pass
    port=Port()
    monkeypatch.setitem(sys.modules,'serial',types.SimpleNamespace(Serial=lambda:port))
    monkeypatch.setattr(capturar.threading,'Thread',lambda **kwargs:types.SimpleNamespace(start=lambda:None))
    monkeypatch.setattr(capturar.time,'sleep',lambda _:None)
    p=tmp_path/'capture.csv'
    monkeypatch.setattr(sys,'argv',['capturar','--port','MOCK','--salida',str(p)])
    with pytest.raises(KeyboardInterrupt):capturar.main()
    assert port.sent==[b'S\n']
    assert '999,0.00' in p.with_suffix('.txt').read_text()
    assert '# CAPTURA_INCOMPLETA' in p.read_text()
    samples,_=leer_ensayo(p)
    assert len(samples)==1 and samples[0]['t_ms']==100


def test_legacy_eight_column_reading(tmp_path):
    p=tmp_path/'old.csv'
    p.write_text('t_ms,modo,ref,w,e,u,pwm,nueva\n0,OA,0,8,8,0,0,1\n20,OA,0,7,7,.25,0,1\n')
    m,_=leer_ensayo(p)
    assert [r['w'] for r in m]==[8,7] and m[1]['nueva']==1


def test_fit_recovers_known_synthetic_parameters():
    a=np.arange(-2,3,.1);b=a+.1
    ensayos=[(a,b,8-.1*(a+b)/2-5*u*escalon_promedio(a,b,.4,.08),u) for u in (.25,.5,.75)]
    m=ajustar(ensayos)
    assert m['K']==pytest.approx(5,rel=1e-4)
    assert m['tau']==pytest.approx(.4,rel=1e-4)
    assert m['L']==pytest.approx(.08,abs=1e-5)
    assert m['condicion_jacobiano_escalado']<1e6
    assert m['rmse_ajuste_rad_s']<1e-5


def test_unidentifiable_fit_rejected():
    a=np.arange(-2,3,.1);b=a+.1
    with pytest.raises(ValueError,match='separar'):
        ajustar([(a,b,np.full(a.shape,8.),u) for u in (.25,.5)])


def test_identification_separates_pwm_and_keeps_model_provisional(tmp_path,monkeypatch):
    a=np.array([-.2,-.1,0,.1,.2,.3]);b=a+.05
    ensayos=[(a,b,np.ones(6),u) for u in (.25,.5)]
    monkeypatch.setattr(identificar_modelo,'cargar_ensayos',lambda *args:(ensayos,['a.csv','b.csv']))
    monkeypatch.setattr(identificar_modelo,'pwm_durante_frenado',lambda p:110 if p.name=='a.csv' else 90)
    with pytest.raises(ValueError,match='distintos PWM'):
        identificar_modelo.identificar(tmp_path,80)
    monkeypatch.setattr(identificar_modelo,'pwm_durante_frenado',lambda _:110)
    monkeypatch.setattr(identificar_modelo,'ajustar',lambda _:dict(K=5,tau=.4,L=.08,w_inicial_media_rad_s=8))
    m=identificar_modelo.identificar(tmp_path,80)
    assert m['condiciones']['pwm_durante_frenado']==110
    assert m['condiciones']['validado'] is False


def test_validation_pwm_must_match(tmp_path,monkeypatch):
    (tmp_path/'validacion').mkdir();(tmp_path/'validacion/a.csv').write_text('test')
    a=np.array([-.2,-.1,0,.1,.2,.3]);b=a+.05
    monkeypatch.setattr(validar_modelo,'cargar_ensayos',lambda *args: ([(a,b,np.ones(6),.25)],['validacion/a.csv']))
    monkeypatch.setattr(validar_modelo,'pwm_durante_frenado',lambda _:90)
    m=dict(K=5,tau=.4,L=.08,tau_a=0,deriva_rad_s2=.1,
        condiciones=dict(w_objetivo_rpm=80,archivos=[],u_min=.25,u_max=.75,pwm_durante_frenado=110))
    with pytest.raises(ValueError,match='PWM de validacion'):
        validar_modelo.validar(tmp_path,m)


def test_validation_keeps_parameters_and_does_not_authorize(tmp_path,monkeypatch):
    (tmp_path/'validacion').mkdir();(tmp_path/'validacion/a.csv').write_text('independent')
    a=np.array([-.2,-.1,0,.1,.2,.3]);b=a+.05
    w=8-.1*(a+b)/2-5*.25*escalon_promedio(a,b,.4,.08)
    monkeypatch.setattr(validar_modelo,'cargar_ensayos',lambda *args: ([(a,b,w,.25)],['validacion/a.csv']))
    monkeypatch.setattr(validar_modelo,'pwm_durante_frenado',lambda _:110)
    m=dict(K=5,tau=.4,L=.08,tau_a=0,deriva_rad_s2=.1,
        condiciones=dict(w_objetivo_rpm=80,archivos=[],u_min=.25,u_max=.75,pwm_durante_frenado=110))
    original=json.dumps(m,sort_keys=True)
    report=validar_modelo.validar(tmp_path,m)
    assert report['validado'] is False and report['pwm_durante_frenado']==110
    assert report['rmse_conjunto_rad_s']<1e-12
    assert json.dumps(m,sort_keys=True)==original


def test_unvalidated_design_never_prints_actuator_commands(tmp_path,monkeypatch,capsys):
    import disenar_controlador as design
    p=tmp_path/'model.json'
    p.write_text(json.dumps(dict(K=5,tau=.4,L=.08,tau_a=0,intervalo_mediano_sensor_s=.1,
        condiciones=dict(pwm_durante_frenado=110,w_inicial_media_rad_s=8,validado=False,ppr=8,ts_ms=20))))
    monkeypatch.setattr(sys,'argv',['design','--modelo',str(p)])
    monkeypatch.setattr(design,'FIGURAS',tmp_path/'plots')
    design.main()
    out=capsys.readouterr().out
    assert 'SOLO SIMULACION' in out
    assert 'No se generan comandos' in out
    assert 'Comandos para el banco' not in out and 'KP0.' not in out


def test_missing_or_unpowered_model_cannot_design(tmp_path):
    p=tmp_path/'model.json'
    with pytest.raises(ValueError,match='predeterminada'):
        cargar_modelo(p)
    p.write_text(json.dumps(dict(K=5,tau=.4,L=.08,condiciones=dict(pwm_durante_frenado=0))))
    with pytest.raises(ValueError,match='PWM sostenido'):
        cargar_modelo(p)


def test_historical_regression_oa_and_coast():
    data=Path(__file__).resolve().parents[1]/'datos/historicos'
    expected={'COAST':139,'OA_U025':95,'OA_U050':95,'OA_U075':95,
              'PILOTO_V32':119,'TESTMOTOR':89}
    for name in expected:
        samples,events=leer_ensayo(data/f'{name}.csv')
        assert len(samples)==expected[name] and samples[-1]['estado']=='RELEASE'
        assert any(e.startswith('# FIN ') for e in events)
        if name.startswith('OA_'):
            with pytest.raises(ValueError):
                preparar_ensayo(data/f'{name}.csv',{'OA_U025':.25,'OA_U050':.5,'OA_U075':.75}[name])


@pytest.fixture
def serial_capture(tmp_path, monkeypatch):
    """Run the real receive loop with USB chunks, without opening a device."""
    import types
    import capturar

    def run(chunks):
        chunks = list(chunks)
        class Port:
            def __init__(self): self.sent = []
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def readline(self):
                if chunks: return chunks.pop(0)
                raise KeyboardInterrupt
            def write(self, data): self.sent.append(data)
            def flush(self): pass
        port = Port()
        monkeypatch.setitem(sys.modules, 'serial', types.SimpleNamespace(Serial=lambda: port))
        monkeypatch.setattr(capturar.threading, 'Thread',
                            lambda **kwargs: types.SimpleNamespace(start=lambda: None))
        monkeypatch.setattr(capturar.time, 'sleep', lambda _: None)
        path = tmp_path / 'session.csv'
        monkeypatch.setattr(sys, 'argv', ['capturar', '--port', 'MOCK', '--salida', str(path)])
        with pytest.raises(KeyboardInterrupt):
            capturar.main()
        assert port.sent == [b'S\n']
        return path
    return run


@pytest.mark.parametrize('recover', [False, True], ids=['normal_header', 'recovered_header'])
def test_residual_fragments_then_piloto_and_duplicate_headers(capture, serial_capture, recover):
    rows, _ = capture
    residuals = []
    for seq, t in [(59, 67017), (60, 67117)]:
        r = row(t*1000, 'RELEASE', pwm=0, valid=0)
        r[15] = 'NONE'
        residuals += [f'# FILA seq={seq}', ','.join(r)]
    residuals += ['# FIN modo=NONE perdidas=0 filas=60',
                  '# INICIO modo=NONE', '# PARADA:USUARIO',
                  '# LOG_USB_PERDIDO total=9', '67199,0.0',
                  ','.join(HEADER), '# PWM_PREPARACION=110']
    lines = residuals + ['# INICIO modo=PILOTO PPR=8 secuencias=1']
    if not recover:
        lines += [','.join(HEADER)]
    for seq, r in enumerate(rows, 1):
        lines += [f'# FILA seq={seq}', ','.join(r)]
        if seq == 1:
            lines += [','.join(HEADER), ','.join(HEADER)]
    lines += ['# ESCALON t_us=1000000 u=.25',
              f'# FIN modo=PILOTO perdidas=0 filas={len(rows)}']
    # A residual FIN after the real finish must not alter the session either.
    lines += ['# FIN modo=NONE perdidas=0 filas=60']
    chunks = []
    for line in lines:
        data = (line + '\n').encode()
        chunks += [data[:7], b'', data[7:19], data[19:]]
    path = serial_capture(chunks)
    csv_text = path.read_text()
    raw = path.with_suffix('.txt').read_text()
    assert '\n'.join(lines) + '\n' in raw
    assert 'NONE' not in csv_text and '67199' not in csv_text
    assert '# CAPTURA_INCOMPLETA' not in csv_text
    assert csv_text.count(','.join(HEADER)) == 1
    assert ('# ENCABEZADO_RECUPERADO' in csv_text) == recover
    samples, events = leer_ensayo(path)
    assert len(samples) == 21 and samples[0]['t_ms'] == 0
    assert [e for e in events if e.startswith('# FILA ')] == [
        f'# FILA seq={i}' for i in range(1, 22)]
    validar_integridad(samples, events)
    a, b, w, u = preparar_ensayo(path, .25)
    assert len(w) == 17 and u == .25
    assert auditar(path)['apta_para_identificacion'] is True
    assert (auditar(path)['intervalos_antes'], auditar(path)['intervalos_despues']) == (8, 9)


@pytest.mark.parametrize('start', ['', '# INICIO modo=NONE', '# INICIO',
                                  '# INICIO modo=UNKNOWN', '# INICIO modo=PILOTO modo=OA'],
                         ids=['absent', 'none', 'missing_mode', 'unknown', 'ambiguous'])
def test_recovery_requires_unambiguous_start(start):
    session, out = SesionCaptura(), io.StringIO()
    for line in [start, ','.join(HEADER), '# FILA seq=59', ','.join(row(67017000)),
                 '# FIN modo=NONE perdidas=0 filas=60']:
        guardar_linea(line, out, session)
    assert session.estado == EstadoSesion.ESPERA
    assert session.encabezado is None and out.getvalue() == ''


def test_none_records_do_not_finish_active_session():
    out, session = io.StringIO(), SesionCaptura()
    guardar_linea('# INICIO modo=PILOTO', out, session)
    r = row(67017000, 'RELEASE'); r[15] = 'NONE'
    for line in ['# INICIO modo=NONE', '# FILA seq=60', ','.join(r),
                 '# FIN modo=NONE perdidas=0 filas=60']:
        guardar_linea(line, out, session)
    assert session.estado == EstadoSesion.ACTIVA and session.encabezado is None
    assert out.getvalue() == '# INICIO modo=PILOTO\n'
    guardar_linea(','.join(row(0, 'SETTLE')), out, session)
    guardar_linea('# FIN modo=PILOTO perdidas=0 filas=1', out, session)
    assert session.estado == EstadoSesion.FINALIZADA
    before = out.getvalue()
    guardar_linea(','.join(row(100000)), out, session)
    guardar_linea(','.join(HEADER), out, session)
    assert out.getvalue() == before


@pytest.mark.parametrize('finished', [False, True], ids=['active', 'finished'])
@pytest.mark.parametrize('mode', ['PILOTO', 'COAST'], ids=['same_mode', 'other_mode'])
def test_second_real_start_rejected_before_writing(finished, mode):
    out, session = io.StringIO(), SesionCaptura()
    guardar_linea('# INICIO modo=PILOTO', out, session)
    if finished:
        guardar_linea('# FIN modo=PILOTO perdidas=0', out, session)
    before = out.getvalue()
    with pytest.raises(ValueError, match='archivo distinto'):
        guardar_linea(f'# INICIO modo={mode}', out, session)
    assert out.getvalue() == before


@pytest.mark.parametrize('line', ['# FIN modo=COAST perdidas=0',
                                '# FIN perdidas=0', '# INICIO modo=UNKNOWN',
                                ','.join(row(0)[:15] + ['COAST'] + row(0)[16:]),
                                't_ms,modo,ref,w,e,u,pwm,nueva'],
                         ids=['wrong_finish', 'ambiguous_finish', 'ambiguous_start',
                              'other_mode_row', 'changed_schema'])
def test_active_session_rejects_ambiguous_or_mixed_records(line):
    out, session = io.StringIO(), SesionCaptura()
    guardar_linea('# INICIO modo=PILOTO', out, session)
    guardar_linea(','.join(row(0)), out, session)
    before = out.getvalue()
    with pytest.raises(ValueError):
        guardar_linea(line, out, session)
    assert out.getvalue() == before


@pytest.mark.parametrize('fault', ['sequence', 'usb', 'row'], ids=['missing_sequence', 'usb_loss', 'partial_row'])
def test_session_filter_keeps_integrity_failures(capture, tmp_path, fault):
    rows, _ = capture
    out, session = io.StringIO(), SesionCaptura()
    guardar_linea('# INICIO modo=PILOTO PPR=8 secuencias=1', out, session)
    for seq, r in enumerate(rows, 1):
        if fault != 'sequence' or seq != 8:
            guardar_linea(f'# FILA seq={seq}', out, session)
        guardar_linea(','.join(r[:10] if fault == 'row' and seq == 8 else r), out, session)
    guardar_linea('# ESCALON t_us=1000000 u=.25', out, session)
    if fault == 'usb':
        guardar_linea('# LOG_USB_PERDIDO total=1', out, session)
    guardar_linea(f'# FIN modo=PILOTO perdidas={int(fault == "usb")} filas={len(rows)}', out, session)
    path = tmp_path / 'fault.csv'; path.write_text(out.getvalue(), encoding='utf-8')
    with pytest.raises(ValueError):
        preparar_ensayo(path, .25)
    assert auditar(path)['apta_para_identificacion'] is False
    if fault == 'row':
        assert '# FILA_INVALIDA ' in out.getvalue()
    if fault == 'usb':
        assert '# LOG_USB_PERDIDO total=1' in out.getvalue()


def test_legacy_txt_events_still_used(capture):
    _, save = capture
    path = save()
    path.with_suffix('.txt').write_text('# LOG_USB_PERDIDO total=1\n', encoding='utf-8')
    with pytest.raises(ValueError, match='captura con fallo'):
        preparar_ensayo(path, .25)


@pytest.mark.parametrize('started', [False, True], ids=['waiting', 'active'])
def test_none_finish_cannot_make_incomplete_capture_complete(serial_capture, started):
    lines = ['# INICIO modo=PILOTO', ','.join(HEADER), ','.join(row(0))] if started else []
    lines += ['# FIN modo=NONE perdidas=0 filas=60']
    path = serial_capture([(line+'\n').encode() for line in lines])
    assert '# CAPTURA_INCOMPLETA' in path.read_text()
    assert '# FIN modo=NONE' not in path.read_text()
    assert '# FIN modo=NONE' in path.with_suffix('.txt').read_text()


def test_none_finish_preserves_pending_sequence():
    session, out = SesionCaptura(), io.StringIO()
    for line in ['# INICIO modo=PILOTO secuencias=1', '# FILA seq=1',
                 '# FIN modo=NONE perdidas=0 filas=60',
                 '# FIN modo=PILOTO perdidas=0 filas=0']:
        guardar_linea(line, out, session)
    assert '# FILA seq=1\n' in out.getvalue()


def test_legacy_capture_still_accepts_explicit_header(tmp_path):
    out, session = io.StringIO(), SesionCaptura()
    for line in ['# INICIO modo=OA', 't_ms,modo,ref,w,e,u,pwm,nueva',
                 '0,OA,0,8,8,0,0,1', '# FIN modo=OA perdidas=0']:
        guardar_linea(line, out, session)
    path = tmp_path/'legacy.csv'; path.write_text(out.getvalue(), encoding='utf-8')
    samples, events = leer_ensayo(path)
    assert samples[0]['w'] == 8 and len(samples) == 1
    assert session.estado == EstadoSesion.FINALIZADA
    validar_integridad(samples, events)
