"""Software-only synthetic cases and immutable real-capture regressions."""
import copy
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import quad

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/python'))
import comparar_modelos as cm
from leer_ensayo import ENCABEZADO_FIRMWARE
from identificar_modelo import preparar_ensayo, ajustar

DATA = cm.ROOT/'datos/modelado_v36'


@pytest.fixture
def synthetic_capture(tmp_path):
    """Synthetic pulse train, physical step at 1.02 s, first ACTIVE row 1.15 s."""
    rows = []
    for i in range(21):
        pulse = i*100000
        t = pulse+50000
        state = 'SETTLE' if i == 0 else 'RELEASE' if i == 20 else 'ACTIVE' if i >= 11 else 'WARM'
        pwm = 0 if state in ('SETTLE','RELEASE') else 110
        valid = i > 0
        w = 2*np.pi/.8 if valid else float('nan')
        rows.append([t//1000,0,w,w,.25 if state=='ACTIVE' else 0,w*60/(2*np.pi),i,
                     100000 if valid else 0, int(valid),50,int(valid),0,pwm,1262 if state=='ACTIVE' else 1225,
                     state,'PILOTO',0,0,0,0,t,50000 if valid else 0,8])
    rows[10][0]=1010;rows[10][20]=1010000;rows[10][21]=10000
    events=['# INICIO modo=PILOTO PPR=8', '# PILOTO_EVENT t_us=100000 estado=WARM',
            '# ESCALON t_us=1020000 u=.25', '# PILOTO_EVENT t_us=1020200 estado=ACTIVE',
            '# PILOTO_EVENT t_us=1980000 estado=RELEASE', '# FIN modo=PILOTO perdidas=0']
    p=tmp_path/'synthetic.csv'
    def save():
        with p.open('w',encoding='utf-8',newline='') as f:
            f.write('\n'.join(events)+'\n')
            writer=csv.writer(f);writer.writerow(ENCABEZADO_FIRMWARE);writer.writerows(rows)
        return p
    return rows,events,save


def test_exact_event_recovers_post_interval_discarded_by_row(synthetic_capture):
    _,_,save=synthetic_capture
    p=save();old=preparar_ensayo(p,.25);new,report=cm.preparar_fisico(p,.25)
    assert sum(old[0]>=0)==7
    assert sum(new[0]>=0)==8
    assert np.any(np.isclose(new[0],.08))  # interval starts 1.1, before row 1.15
    assert not np.any((new[0]<0)&(new[1]>0))
    assert [d['motivo'] for d in report['intervalos']].count('cruza_escalon')==1
    assert [d['motivo'] for d in report['intervalos']].count('cruza_liberacion')==1


def test_complete_pre_interval_in_active_row_is_kept(synthetic_capture):
    rows,_,save=synthetic_capture
    # Pulse 1.0 first received after the physical step, before next pulse.
    rows[10][0]=1021;rows[10][20]=1021000;rows[10][21]=21000
    rows[10][4]=.25;rows[10][14]='ACTIVE'
    new,_=cm.preparar_fisico(save(),.25)
    assert np.any(np.isclose(new[1],-.02))
    assert sum(new[1]<=0)==9


@pytest.mark.parametrize('column,value',[(8,0),(10,0),(11,1)],ids=['not_new','invalid','bound'])
def test_invalid_bound_and_held_values_never_enter_fit(synthetic_capture,column,value):
    rows,_,save=synthetic_capture
    rows[14][column]=value
    e,_=cm.preparar_fisico(save(),.25)
    assert sum(e[0]>=0)==7
    assert not np.any(np.isclose(e[1],.38))


def test_duplicate_pulse_is_not_a_second_observation(synthetic_capture):
    rows,_,save=synthetic_capture
    r=copy.deepcopy(rows[14]);r[0]+=10;r[20]+=10000;r[21]+=10000
    rows.insert(15,r)
    e,_=cm.preparar_fisico(save(),.25)
    assert sum(e[0]>=0)==8
    assert len(set(np.round(e[1],8)))==len(e[1])


@pytest.mark.parametrize('event_change', ['missing_release','duplicate_warm','reversed_release','missing_step'])
def test_missing_ambiguous_or_reversed_physical_events_rejected(synthetic_capture,event_change):
    _,events,save=synthetic_capture
    if event_change=='missing_release':events.pop(4)
    elif event_change=='duplicate_warm':events.append(events[1])
    elif event_change=='missing_step':events.pop(2)
    else:events[4]='# PILOTO_EVENT t_us=900000 estado=RELEASE'
    with pytest.raises(ValueError,match='Evento físico|Orden de eventos|ESCALON exacto'):
        cm.preparar_fisico(save(),.25)


@pytest.mark.parametrize('change', ['fault','pulse_jump','missing_finish'])
def test_physical_extractor_preserves_existing_integrity_guards(synthetic_capture,change):
    rows,events,save=synthetic_capture
    if change=='fault':events.append('# PARADA:USUARIO')
    elif change=='pulse_jump':rows.pop(14)
    else:events.pop()
    with pytest.raises(ValueError,match='captura con fallo|pulsos no registrados|finalizacion'):
        cm.preparar_fisico(save(),.25)


def test_physical_extractor_rejects_insufficient_post_data(synthetic_capture):
    rows,events,save=synthetic_capture
    events[4]='# PILOTO_EVENT t_us=1380000 estado=RELEASE'
    for r in rows[14:]:r[4]=0;r[12]=0;r[14]='RELEASE'
    with pytest.raises(ValueError,match='2 intervalos previos y 4 posteriores'):
        cm.preparar_fisico(save(),.25)


def test_inconsistent_physical_period_is_rejected(synthetic_capture):
    rows,_,save=synthetic_capture
    rows[14][7]=101000
    with pytest.raises(ValueError,match='Periodo no corresponde'):
        cm.preparar_fisico(save(),.25)


@pytest.mark.parametrize('change', ['ppr','pwm','level','input'])
def test_incompatible_operating_conditions_rejected(synthetic_capture,change):
    rows,_,save=synthetic_capture
    if change=='ppr':
        for r in rows:r[22]=4
    elif change=='pwm':
        for r in rows:
            if r[12]==110:r[12]=90
    elif change=='level':
        for r in rows:
            if r[4]:r[4]=.5
    else:rows[14][4]=.5
    with pytest.raises(ValueError,match='PPR8|Nivel distinto|Entrada activa'):
        cm.preparar_fisico(save(),.25)


@pytest.mark.parametrize('tau',[0.,.0001,.2,20.])
def test_interval_average_matches_independent_integration(tau):
    a=np.array([-.2,.02,.09,.14]);b=np.array([-.1,.09,.14,.5]);delay=.1
    result=cm.forma(a,b,tau,delay)
    def f(t):return (1-np.exp(-(t-delay)/tau)) if tau and t>delay else float(t>delay) if not tau else 0.
    expected=np.array([quad(f,x,y,points=[delay] if x<delay<y else None)[0]/(y-x) for x,y in zip(a,b)])
    np.testing.assert_allclose(result,expected,atol=1e-8)


def synthetic_trials():
    a=np.arange(-2,3,.08);b=a+.08
    return [(a,b,8+i*.4-.1*(a+b)/2-5*u*cm.forma(a,b,.4,.08),u) for i,u in enumerate((.25,.5))]


def test_fit_recovers_known_dynamics_without_selection_data():
    p=cm.ajustar_candidato(synthetic_trials())
    assert p['K']==pytest.approx(5,rel=1e-4)
    assert p['tau']==pytest.approx(.4,rel=1e-4)
    assert p['L']==pytest.approx(.08,abs=1e-5)
    assert p['deriva']==pytest.approx(.1,rel=1e-4)
    assert p['jacobiano']['rango']==6 and p['sse']<1e-10
    assert not p['validado']


@pytest.mark.parametrize('tipo', ['M0','M2','M3','M5','M6'])
def test_candidate_structures_recover_distinct_known_responses(tipo):
    a=np.arange(-2,3,.08);b=a+.08;t=(a+b)/2
    tau=0. if tipo in ('M0','M3') else .4
    delay=.123 if tipo in ('M3','M5','M6') else 0.
    trials=[]
    for i,u in enumerate((.25,) if tipo=='M5' else (.25,.5)):
        gain=0. if tipo=='M0' else 5.+2*i if tipo=='M6' else 5.
        trials.append((a,b,8+i*.4-.1*t-gain*u*cm.forma(a,b,tau,delay),u))
    p=cm.ajustar_candidato(trials,tipo)
    assert p['sse']<1e-9
    assert p['deriva']==pytest.approx(.1,abs=1e-5)
    if tipo=='M0':assert p['sin_freno'] and p['parametros_libres']==3
    else:
        assert p['tau']==pytest.approx(tau,abs=1e-5)
        assert p['L']==pytest.approx(delay,abs=1e-5)
        if tipo=='M6':
            assert p['K_0.25']==pytest.approx(5,abs=1e-4)
            assert p['K_0.5']==pytest.approx(7,abs=1e-4)
        else:assert p['K']==pytest.approx(5,abs=1e-4)


def test_resolution_constraint_is_enforced_and_labeled_provisional():
    p=cm.ajustar_candidato(synthetic_trials(),'M4',tau_min=.8)
    assert p['tau']>=.8
    assert p['limites_numericos']['tau'][0]==.8
    assert p['sse']>1e-4  # constraint genuinely changes a known faster response
    assert not p['validado']


def test_selection_anchors_only_pre_data_and_never_refits():
    e=synthetic_trials()[0];p=cm.ajustar_candidato(synthetic_trials())
    original=copy.deepcopy(p);pred=cm.predecir(p,e)
    changed=list(e);changed[2]=e[2].copy();changed[2][e[0]>=0]+=100
    np.testing.assert_allclose(cm.predecir(p,tuple(changed)),pred,atol=1e-12)
    assert p==original


def test_domains_prohibit_extrapolation():
    trials=synthetic_trials()
    p=cm.ajustar_candidato(trials[:1],'M5')
    with pytest.raises(ValueError,match='U0.25'):cm.predecir(p,trials[1])
    p=cm.ajustar_candidato(trials,'M6')
    with pytest.raises(ValueError,match='no extrapola'):
        cm.predecir(p,(*trials[0][:3],.75))


def test_metrics_bias_max_negative_r2_and_constant_series():
    m=cm.metricas([1,2,3],[3,4,5],[1,2,1])
    assert m['rmse']==m['mae']==m['max_abs']==m['sesgo']==2
    assert m['r2']==-5 and m['rmse_ponderado_tiempo']==2
    assert cm.metricas([1,1],[2,2])['r2'] is None


def test_real_counts_and_csv_txt_alignment():
    groups,paths,audit=cm.cargar(DATA)
    assert [(r['conteos_fisicos']['antes'],r['conteos_fisicos']['despues']) for r in audit]==[(19,8),(19,7),(19,8),(20,6)]
    assert [r['auditor_original']['intervalos_despues'] for r in audit]==[7,6,7,6]
    assert [len(r['recuperados']) for r in audit]==[1,1,1,1]
    assert all(r['relojes_sensor']['eventos_csv_en_txt'] for r in audit)
    assert not set(paths['identificacion'])&set(paths['validacion'])


def test_legacy_numbers_are_reproduced():
    from validar_modelo import validar
    groups,paths,_=cm.cargar(DATA)
    trials=[preparar_ensayo(DATA/n,e[3]) for n,e in zip(paths['identificacion'],groups['identificacion'])]
    p=ajustar(trials)
    assert p['K']==pytest.approx(4.6687534144,rel=1e-6)
    assert p['tau']==pytest.approx(.047105729,rel=1e-6)
    assert p['L']==pytest.approx(.654949099,rel=1e-6)
    assert p['rmse_ajuste_rad_s']==pytest.approx(.612807579,abs=1e-8)
    p['condiciones']=dict(w_objetivo_rpm=100,archivos=paths['identificacion'],pwm_durante_frenado=110,u_min=.25,u_max=.5)
    result=validar(DATA,p)
    assert result['rmse_conjunto_rad_s']==pytest.approx(1.776031799,abs=1e-8)
    assert not result['validado']


def test_manifest_duplicate_between_splits_is_rejected(tmp_path):
    import shutil
    for g in ('identificacion','validacion'):
        (tmp_path/g).mkdir()
        for f in (DATA/g).glob('*'):shutil.copy2(f,tmp_path/g/f.name)
    shutil.copy2(DATA/'condiciones_ensayos.csv',tmp_path/'condiciones_ensayos.csv')
    target=next((tmp_path/'validacion').glob('*u025*.csv'))
    target.write_bytes(next((tmp_path/'identificacion').glob('*u025*.csv')).read_bytes())
    with pytest.raises(ValueError,match='duplicada'):cm.cargar(tmp_path)


def test_output_guard_does_not_write_into_original_data(tmp_path):
    with pytest.raises(ValueError,match='carpeta comparacion_modelos'):
        cm.ejecutar(DATA,DATA/'identificacion')
    assert not (tmp_path/'comparacion_modelos').exists()


def test_delivered_results_preserve_originals_and_never_authorize():
    out=DATA/'comparacion_modelos'
    c=json.loads((out/'comparacion_modelos.json').read_text(encoding='utf-8'))
    params=json.loads((out/'parametros_modelos.json').read_text(encoding='utf-8'))
    assert c['validacion_usada_para_seleccion']
    assert not c['validado'] and not c['ganancias_fisicas_autorizadas']
    assert set(params)=={'M0','M1','M1c','M2','M3','M4','M5','M6'}
    assert all(p['validado'] is False for p in params.values())
    assert c['resultados']['M5']['seleccion']['conjunto']['n']==8
    assert all(x['u']==.25 for x in c['resultados']['M5']['seleccion']['ensayos'])
    for item in json.loads((out/'manifest_originales.json').read_text(encoding='utf-8')):
        assert hashlib.sha256((cm.ROOT/item['archivo']).read_bytes()).hexdigest()==item['sha256']
    assert len(list((out/'graficas').glob('*.png')))>=8
    for name in ('resumen_modelos.csv','diagnostico_identificabilidad.json','INFORME_COMPARACION_MODELOS.md','RECOMENDACION_CONTROLADOR.md'):
        assert (out/name).stat().st_size>0
