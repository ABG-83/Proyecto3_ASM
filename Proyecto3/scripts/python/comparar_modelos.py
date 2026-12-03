"""Comparación V3.6 exclusivamente offline; no importa interfaces de hardware.

El extractor físico es una corrección separada: no cambia preparar_ensayo ni
los resultados históricos. Ver INFORME_COMPARACION_MODELOS.md para supuestos.
"""
import argparse
import csv
import hashlib
import json
import platform
import re
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import scipy
from scipy.optimize import least_squares, lsq_linear

from leer_ensayo import leer_ensayo, validar_integridad
from identificar_modelo import (instante_escalon, preparar_ensayo, ajustar,
                                escalon_promedio)
from validar_modelo import validar
from auditar_captura import auditar

ROOT = Path(__file__).resolve().parents[2]
EPS = 1e-9


def evento_unico(eventos, estado):
    encontrados = [re.match(r'# PILOTO_EVENT t_us=(\d+) estado=' + estado + r'\b', e)
                   for e in eventos]
    encontrados = [float(m[1]) / 1e6 for m in encontrados if m]
    if len(encontrados) != 1:
        raise ValueError(f'Evento físico {estado} ausente o ambiguo')
    return encontrados[0]


def preparar_fisico(archivo, nivel):
    """Intervalos nominales Δθ=2π/PPR entre eventos exactos, nunca por fila.

    Se restringe deliberadamente a PILOTO sostenido PPR8. Los estados no
    cambian el PWM entre KICK y WARM. RELEASE marca el estado después de las
    órdenes de corte/liberación, no una medición de la fuerza mecánica.
    """
    muestras, eventos = leer_ensayo(archivo)
    validar_integridad(muestras, eventos)
    if sum(bool(re.match(r'# ESCALON t_us=\d+\b',e)) for e in eventos) != 1:
        raise ValueError('Se requiere ESCALON exacto único, sin sustituir por ACTIVE')
    origen, i0 = instante_escalon(muestras, eventos)
    if muestras[0]['modo'] != 'OA' or 't_pulso' not in muestras[0]:
        raise ValueError('Se requiere PILOTO/OA con reloj físico')
    warm, release = (evento_unico(eventos, s) for s in ('WARM', 'RELEASE'))
    active = evento_unico(eventos, 'ACTIVE')
    pwm = muestras[i0]['pwm']
    if not warm < origen <= active < release or active-origen > .001:
        raise ValueError('Orden de eventos físicos inconsistente')
    if pwm != 110 or any(m['ppr'] != 8 for m in muestras):
        raise ValueError('Comparación restringida a PWM110 PPR8')
    if abs(muestras[i0]['u']-nivel) > 1e-6:
        raise ValueError('Nivel distinto al declarado')
    for m in muestras:
        if warm <= m['t'] < origen and (m['pwm'] != pwm or m['u'] != 0):
            raise ValueError('Entrada previa inconsistente')
        if active <= m['t'] < release and (m['pwm'] != pwm or m['u'] != nivel):
            raise ValueError('Entrada activa inconsistente')
    datos, detalles = [], []
    vistos = set()
    ultimo = None
    for fila, m in enumerate(muestras, 1):
        if not m['nueva']:
            continue
        fin = m['t_pulso']
        inicio = fin-m['periodo_s']
        if fin in vistos:
            continue
        vistos.add(fin)
        if fin > m['t']+EPS or inicio < -EPS:
            raise ValueError('Intervalo físico fuera del reloj de captura')
        if ultimo and m['pulsos'] == ultimo['pulsos']+1:
            if abs(inicio-ultimo['t_pulso']) > 2e-6:
                raise ValueError('Periodo no corresponde a pulsos consecutivos')
        ultimo = m
        a, b = inicio-origen, fin-origen
        a = 0. if abs(a) < EPS else a
        b = 0. if abs(b) < EPS else b
        motivo = 'fuera_ventana'
        if a < 0 < b:
            motivo = 'cruza_escalon'
        elif inicio < release < fin:
            motivo = 'cruza_liberacion'
        elif inicio >= max(warm, origen-2)-EPS and b <= 0:
            motivo = 'antes'
        elif a >= 0 and fin <= release+EPS:
            motivo = 'despues'
        aceptado = motivo in ('antes', 'despues')
        detalles.append(dict(fila=fila, pulso=m['pulsos'], inicio_s=a, fin_s=b,
                             t_fila_s=m['t']-origen, motivo=motivo, aceptado=aceptado))
        if aceptado:
            datos.append((a, b, 2*np.pi/(m['ppr']*m['periodo_s'])))
    if not datos:
        raise ValueError('Sin intervalos físicos')
    a, b, w = np.asarray(datos).T
    if sum(b <= 0) < 2 or sum(a >= 0) < 4:
        raise ValueError('Se requieren 2 intervalos previos y 4 posteriores')
    return (a, b, w, nivel), dict(origen_s=origen, warm_s=warm, release_s=release,
                                 duracion_orden_s=release-origen, intervalos=detalles)


def forma(a, b, tau, retardo):
    if tau == 0:
        return (np.maximum(b-retardo, 0)-np.maximum(a-retardo, 0))/(b-a)
    return escalon_promedio(a, b, tau, retardo)


def metricas(real, predicha, duraciones=None):
    real, predicha = np.asarray(real), np.asarray(predicha)
    e = predicha-real
    sst = float(np.sum((real-real.mean())**2))
    return dict(n=len(e), rmse=float(np.sqrt(np.mean(e**2))),
                mae=float(np.mean(abs(e))), max_abs=float(np.max(abs(e))),
                sesgo=float(e.mean()), r2=float(1-np.sum(e**2)/sst) if sst > 1e-12 else None,
                rmse_ponderado_tiempo=float(np.sqrt(np.average(e**2, weights=duraciones)))
                if duraciones is not None else None)


def diseno(ensayos, tau, retardo, por_nivel=False, sin_freno=False, sin_deriva=False):
    niveles = sorted({e[3] for e in ensayos}) if por_nivel else [None]
    ng = 0 if sin_freno else len(niveles)
    nombres = ([] if sin_freno else [f'K_{u}' if u is not None else 'K' for u in niveles])
    nombres += [] if sin_deriva else ['deriva']
    nombres += [f'base_{i}' for i in range(len(ensayos))]
    bloques = []
    for i, (a, b, w, u) in enumerate(ensayos):
        x = np.zeros((len(w), len(nombres)))
        if ng:
            x[:, niveles.index(u) if por_nivel else 0] = -u*forma(a, b, tau, retardo)
        if not sin_deriva:
            x[:, ng] = -(a+b)/2
        x[:, ng+(not sin_deriva)+i] = 1
        bloques.append(x)
    return np.vstack(bloques), nombres


def ajustar_candidato(ensayos, tipo='M1c', tau_min=1e-6, fijo=None, sin_deriva=False,
                      deriva_firmada=False):
    """Sólo recibe identificación. Proyección lineal con K,d,bases >= 0.

    Tau se busca en [1 us,100*T]; el extremo alto es un límite numérico,
    no evidencia física. M4 sustituye el inferior por la resolución mediana.
    """
    fijo = fijo or {}
    dur = min(e[1][-1] for e in ensayos)
    niveles = tipo == 'M6'
    sin_freno = tipo == 'M0'
    variables = [] if sin_freno else (['L'] if tipo == 'M3' else
                                      ['tau'] if tipo == 'M2' else ['tau', 'L'])
    variables = [v for v in variables if v not in fijo]
    limites = {'tau': (tau_min, 100*dur), 'L': (0., dur)}
    y = np.concatenate([e[2] for e in ensayos])

    def resolver(q, completo=False):
        p = dict(tau=0. if tipo == 'M3' or sin_freno else .1, L=0.)
        p.update(fijo)
        p.update(zip(variables, q))
        x, nombres = diseno(ensayos, p['tau'], p['L'], niveles, sin_freno, sin_deriva)
        low = np.zeros(x.shape[1])
        if deriva_firmada and 'deriva' in nombres:
            low[nombres.index('deriva')] = -np.inf
        beta = lsq_linear(x, y, bounds=(low, np.full(len(low), np.inf)), tol=1e-11).x
        r = x@beta-y
        return (p, nombres, beta, r) if completo else r

    soluciones = []
    if variables:
        for tau in (max(tau_min, .015), max(tau_min, .15), max(tau_min, dur)):
            for delay in (0., .3*dur, .7*dur):
                q = [tau if v == 'tau' else delay for v in variables]
                fit = least_squares(resolver, q, bounds=([limites[v][0] for v in variables],
                                    [limites[v][1] for v in variables]),
                                    max_nfev=400, ftol=1e-10, xtol=1e-10, gtol=1e-9)
                if fit.success:
                    soluciones.append(fit)
        if not soluciones:
            raise ValueError('Ningún inicio convergió')
        mejor = min(soluciones, key=lambda f: np.dot(f.fun, f.fun))
        p, nombres, beta, r = resolver(mejor.x, True)
    else:
        p, nombres, beta, r = resolver([], True)
    p.update(dict(zip(nombres, map(float, beta))))
    p.setdefault('deriva', 0.)
    p.update(tipo=tipo, por_nivel=niveles, sin_freno=sin_freno, sin_deriva=sin_deriva,
             validado=False)
    p['parametros_libres'] = len(beta)+len(variables)
    p['sse'] = float(r@r)
    p['limites_numericos'] = limites
    p['multinicios_sse'] = sorted(float(f.fun@f.fun) for f in soluciones)
    # Jacobiano conjunto, NO sólo el reducido por proyección de las bases.
    x, _ = diseno(ensayos, p['tau'], p['L'], niveles, sin_freno, sin_deriva)
    columnas = [x]
    for v in variables:
        h = 1e-5*max(abs(p[v]), .01)
        lo, hi = dict(p), dict(p)
        lo[v] = max(limites[v][0], p[v]-h)
        hi[v] = min(limites[v][1], p[v]+h)
        xl, _ = diseno(ensayos, lo['tau'], lo['L'], niveles, sin_freno, sin_deriva)
        xh, _ = diseno(ensayos, hi['tau'], hi['L'], niveles, sin_freno, sin_deriva)
        columnas.append(((xh-xl)@beta/(hi[v]-lo[v]))[:, None])
    jac = np.hstack(columnas)
    norms = np.linalg.norm(jac, axis=0)
    js = jac/np.where(norms > 0, norms, 1)
    singular = np.linalg.svd(js, compute_uv=False)
    cond = float(np.linalg.cond(js))
    p['jacobiano'] = dict(condicion_escalada=cond if np.isfinite(cond) else None,
                          rango=int(np.linalg.matrix_rank(js)), columnas=jac.shape[1],
                          singulares=singular.tolist())
    # Aproximación local descriptiva bajo errores iid; NO intervalo de confianza.
    cov = np.linalg.pinv(jac.T@jac)*(r@r)/max(1, len(r)-jac.shape[1])
    p['sd_local_iid_no_inferencia'] = dict(zip(nombres+variables, np.sqrt(np.maximum(0, np.diag(cov))).tolist()))
    return p


def predecir(p, ensayo, base=None):
    a, b, w, u = ensayo
    if p['tipo'] == 'M5' and u != .25:
        raise ValueError('M5 sólo es aplicable a U0.25')
    if p.get('por_nivel') and f'K_{u}' not in p:
        raise ValueError('M6 no extrapola a niveles no observados')
    t = (a+b)/2
    if base is None:
        previo = b <= 0
        if not np.any(previo):
            raise ValueError('No hay tramo previo para anclar la predicción')
        base = np.mean(w[previo]+p['deriva']*t[previo])
    k = 0 if p['sin_freno'] else p[f'K_{u}'] if p.get('por_nivel') else p['K']
    return base-p['deriva']*t-k*u*forma(a, b, p['tau'], p['L'])


def evaluar(p, ensayos, archivos, ajuste=False):
    resultados, reales, predichas, duraciones = [], [], [], []
    todos_reales, todos_predichos, todas_duraciones = [], [], []
    for i, (e, archivo) in enumerate(zip(ensayos, archivos)):
        if p['tipo'] == 'M5' and e[3] != .25:
            continue
        a, b, w, u = e
        pred = predecir(p, e, p[f'base_{i}'] if ajuste else None)
        post = a >= 0
        error = pred[post]-w[post]
        acf = float(np.corrcoef(error[:-1], error[1:])[0, 1]) if len(error) > 2 and np.std(error) > 1e-10 else None
        resultados.append(dict(archivo=archivo, u=u, metricas=metricas(w[post], pred[post], (b-a)[post]),
            metricas_toda_ventana=metricas(w, pred, b-a), t_s=((a+b)/2)[post].tolist(),
            inicio_s=a[post].tolist(), fin_s=b[post].tolist(), real=w[post].tolist(),
            predicha=pred[post].tolist(), residuos=error.tolist(), acf1_por_pulso=acf,
            durbin_watson=float(np.sum(np.diff(error)**2)/np.sum(error**2)) if np.sum(error**2)>0 else None))
        reales.extend(w[post]); predichas.extend(pred[post]); duraciones.extend((b-a)[post])
        todos_reales.extend(w);todos_predichos.extend(pred);todas_duraciones.extend(b-a)
    return dict(conjunto=metricas(reales, predichas, duraciones),
                conjunto_toda_ventana=metricas(todos_reales,todos_predichos,todas_duraciones), ensayos=resultados)


def cargar(datos):
    grupos = {g: [] for g in ('identificacion', 'validacion')}
    rutas = {g: [] for g in grupos}
    auditoria = []
    with (datos/'condiciones_ensayos.csv').open(encoding='utf-8-sig') as f:
        filas = list(csv.DictReader(f))
    hashes = set()
    for fila in filas:
        nombre = fila['archivo']
        grupo = Path(nombre).parts[0]
        ruta = (datos/nombre).resolve()
        if grupo not in grupos or not ruta.is_relative_to((datos/grupo).resolve()):
            raise ValueError('Ruta fuera del conjunto autorizado')
        if float(fila['w_objetivo_rpm']) != 100 or int(fila['ppr']) != 8 or float(fila['ts_ms']) != 20:
            raise ValueError('Condición experimental incompatible')
        huella = hashlib.sha256(ruta.read_bytes()).hexdigest()
        if huella in hashes:
            raise ValueError('Captura duplicada entre conjuntos')
        hashes.add(huella)
        e, info = preparar_fisico(ruta, float(fila['u']))
        grupos[grupo].append(e); rutas[grupo].append(nombre)
        legado = preparar_ensayo(ruta, e[3])
        info.update(archivo=nombre, auditor_original=auditar(ruta),
            conteos_fisicos=dict(antes=int(sum(e[1]<=0)), despues=int(sum(e[0]>=0))),
            conteos_identificador_original=dict(antes=int(sum(legado[1]<=0)), despues=int(sum(legado[0]>=0))))
        old_pairs = set(zip(np.round(legado[0], 8), np.round(legado[1], 8)))
        info['recuperados'] = [d for d in info['intervalos'] if d['aceptado'] and
                              (round(d['inicio_s'], 8), round(d['fin_s'], 8)) not in old_pairs]
        muestras, eventos = leer_ensayo(ruta)
        txt = ruta.with_suffix('.txt').read_text(encoding='utf-8-sig')
        relevantes = [s for s in eventos if s.startswith(('# PILOTO_EVENT', '# ESCALON', '# INICIO', '# FIN'))]
        nuevos = [m for m in muestras if m['nueva']]
        info['relojes_sensor'] = dict(
            max_error_t_ms_s=float(max(abs(m['t_ms']/1000-m['t']) for m in muestras)),
            max_error_velocidad_impresa=float(max(abs(m['w']-2*np.pi/(8*m['periodo_s'])) for m in nuevos)),
            max_edad_nueva_s=float(max(m['t']-m['t_pulso'] for m in nuevos)),
            eventos_csv_en_txt=all(s in txt for s in relevantes),
            filas_cota=sum(m['cota'] for m in muestras),
            filas_invalidas=sum(not m['valido'] for m in muestras),
            filas_sin_observacion_nueva=sum(not m['nueva'] for m in muestras))
        auditoria.append(info)
    if any(len(grupos[g]) != 2 or {e[3] for e in grupos[g]} != {.25, .5} for g in grupos):
        raise ValueError('Se esperan las cuatro capturas aprobadas, dos por conjunto')
    return grupos, rutas, auditoria


def perfiles(ensayos, p):
    """SSE perfilada: reestima el resto usando exclusivamente identificación."""
    perfiles = {}
    grids = dict(tau=np.unique(np.r_[np.geomspace(1e-5, 100*min(e[1][-1] for e in ensayos), 28), p['tau']]),
                 L=np.unique(np.r_[np.linspace(0, min(e[1][-1] for e in ensayos), 30), p['L']]),
                 K=np.unique(np.r_[np.linspace(.1, max(15, 2*p['K']), 25), p['K']]))
    # K fijo requiere eliminar su columna y optimizar tau,L.
    for nombre, grid in grids.items():
        puntos = []
        for valor in grid:
            if nombre == 'K':
                # No confundir K con el diccionario de parámetros no lineales.
                def fun(q):
                    x, _ = diseno(ensayos, q[0], q[1])
                    y = np.concatenate([e[2] for e in ensayos])
                    beta = lsq_linear(x[:, 1:], y-x[:, 0]*valor, bounds=(0, np.inf)).x
                    return x[:, 0]*valor+x[:, 1:]@beta-y
                dur = min(e[1][-1] for e in ensayos)
                fs = [least_squares(fun, [p['tau'], l], bounds=([1e-6, 0], [100*dur, dur]), max_nfev=250)
                      for l in (0., p['L'], .8*dur)]
                f = min(fs, key=lambda f: f.fun@f.fun)
                puntos.append(dict(valor=float(valor), sse=float(f.fun@f.fun), tau=float(f.x[0]), L=float(f.x[1])))
            else:
                q = ajustar_candidato(ensayos, fijo={nombre: float(valor)})
                puntos.append(dict(valor=float(valor), sse=q['sse'], K=q['K'], tau=q['tau'], L=q['L']))
        perfiles[nombre] = puntos
    return perfiles


def diagnostico_marcas(archivo, origen):
    muestras, _ = leer_ensayo(archivo)
    # Sólo tramo previo estable: no se calibra geometría con datos post-freno.
    previas = [m for m in muestras if m['nueva'] and m['t_pulso'] <= origen and
               m['t_pulso']-m['periodo_s'] >= origen-2]
    phase = {str(j): [m['periodo_s'] for m in previas if m['pulsos'] % 8 == j] for j in range(8)}
    medias = [np.mean(v) for v in phase.values() if v]
    grupos = []
    for i in range(len(previas)-7):
        sub = previas[i:i+8]
        if all(sub[j+1]['pulsos']-sub[j]['pulsos'] == 1 for j in range(7)):
            grupos.append(dict(t_s=sub[-1]['t_pulso']-origen,
                               w_rad_s=float(2*np.pi/sum(m['periodo_s'] for m in sub))))
    t=np.array([m['t_pulso']-m['periodo_s']/2-origen for m in previas])
    w=np.array([2*np.pi/(8*m['periodo_s']) for m in previas])
    pendiente,base=np.polyfit(t,w,1)
    return dict(periodos_por_fase_s=phase, cv_medias_fase=float(np.std(medias)/np.mean(medias)),
                base_previa_sin_deriva=float(w.mean()), base_previa_lineal_rad_s=float(base),
                deriva_previa_lineal_rad_s2=float(-pendiente),
                dispersion_previa_rad_s=float(np.std(w,ddof=1)),
                rango_periodos_previos_s=[float(min(m['periodo_s'] for m in previas)),float(max(m['periodo_s'] for m in previas))],
                grupos_moviles_solapados_8_marcas=grupos,
                nota='Fase relativa pulsos mod 8, sin índice absoluto. Grupos solapados correlacionados; no entran al ajuste.')


def inventario(datos, salida):
    files = []
    for p in sorted((ROOT/'datos').rglob('*')):
        if p.is_file() and not p.is_relative_to(salida) and p.suffix.lower() in ('.csv', '.txt', '.json'):
            item=dict(archivo=p.relative_to(ROOT).as_posix(), bytes=p.stat().st_size,
                      sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                      uso='seleccion_explicita_manifest' if p.parent.name in ('identificacion', 'validacion') and p.is_relative_to(datos) else 'evidencia_no_ajustada')
            if p.suffix.lower()=='.csv' and 'condiciones' not in p.name:
                try:
                    muestras,eventos=leer_ensayo(p)
                    item['filas_leidas']=len(muestras)
                    validar_integridad(muestras,eventos)
                    item['integridad']='sin_fallos_del_validador; inclusión depende del manifest'
                except ValueError as exc:
                    item['integridad']='rechazada_por_lector_o_integridad'
                    item['motivo_integridad']=str(exc)
            files.append(item)
    return files


def guardar_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def ejecutar(datos, salida):
    datos, salida = datos.resolve(), salida.resolve()
    if not salida.is_relative_to(datos) or salida == datos or salida.name != 'comparacion_modelos':
        raise ValueError('La salida debe ser una carpeta comparacion_modelos dentro de datos')
    grupos, rutas, auditoria = cargar(datos)
    identificacion, seleccion = grupos['identificacion'], grupos['validacion']
    originales = inventario(datos, salida)
    salida.mkdir(parents=True, exist_ok=True)
    (salida/'graficas').mkdir(exist_ok=True)
    legado = [preparar_ensayo(datos/n, e[3]) for n, e in zip(rutas['identificacion'], identificacion)]
    ref = ajustar(legado)
    ref['condiciones'] = dict(w_objetivo_rpm=100, archivos=rutas['identificacion'],
                             pwm_durante_frenado=110, u_min=.25, u_max=.5)
    val_ref = validar(datos, ref)
    m1 = ajustar_candidato(legado, fijo={'tau': ref['tau'], 'L': ref['L']})
    # Ajustar las columnas lineales con tau,L exactos reproduce la referencia.
    m1.update(tipo='M1', parametros_libres=6, K=ref['K'], deriva=ref['deriva_rad_s2'])
    for i,(a,b,w,u) in enumerate(legado):
        m1[f'base_{i}']=float(np.mean(w+m1['deriva']*(a+b)/2+m1['K']*u*forma(a,b,m1['tau'],m1['L'])))
    m1['sse']=float(sum(np.sum((predecir(m1,e,m1[f'base_{i}'])-e[2])**2) for i,e in enumerate(legado)))
    dt = float(np.median(np.concatenate([e[1]-e[0] for e in identificacion])))
    modelos = {'M0': ajustar_candidato(identificacion, 'M0'), 'M1': m1,
        'M1c': ajustar_candidato(identificacion), 'M2': ajustar_candidato(identificacion, 'M2'),
        'M3': ajustar_candidato(identificacion, 'M3'),
        'M4': ajustar_candidato(identificacion, 'M4', tau_min=dt),
        'M5': ajustar_candidato([e for e in identificacion if e[3] == .25], 'M5'),
        'M6': ajustar_candidato(identificacion, 'M6')}
    resultados = {}
    for nombre, p in modelos.items():
        p['polos_rad_s']=[-1/p['tau']] if p['tau']>0 else []
        p['estable_bibo_transferencia']=True
        p['transferencia']='0' if nombre=='M0' else '-K(u) exp(-L*s)/(tau*s+1)' if nombre=='M6' else '-K exp(-L*s)' if nombre=='M3' else '-K exp(-L*s)/(tau*s+1)'
        train = [e for e in identificacion if e[3] == .25] if nombre == 'M5' else identificacion
        names = [n for n, e in zip(rutas['identificacion'], identificacion) if e[3] == .25] if nombre == 'M5' else rutas['identificacion']
        resultados[nombre] = dict(identificacion=evaluar(p, train, names, True),
                                 seleccion=evaluar(p, seleccion, rutas['validacion']))
    # M1 conserva también su jacobiano original libre; el condicional no es comparable.
    modelos['M1']['jacobiano_condicional_tau_L_fijos'] = modelos['M1'].pop('jacobiano')
    modelos['M1']['jacobiano'] = dict(condicion_escalada=ref['condicion_jacobiano_escalado'], rango=6,columnas=6,
                                    nota='Jacobiano libre calculado por ajustar original')
    modelos['M1']['sd_local_iid_condicional_tau_L_fijos'] = modelos['M1'].pop('sd_local_iid_no_inferencia')
    perfiles_resultado = perfiles(identificacion, modelos['M1c'])
    restricciones = []
    for factor in (1e-5, .25, .5, 1., 2., 4.):
        p = ajustar_candidato(identificacion, 'M4', tau_min=max(1e-6, factor*dt))
        restricciones.append(dict(factor_dt=factor, tau_min=max(1e-6, factor*dt), parametros=p,
                                 seleccion=evaluar(p, seleccion, rutas['validacion'])['conjunto']))
    sensibilidad = dict(
        deriva_firmada=ajustar_candidato(identificacion, deriva_firmada=True),
        sin_deriva=ajustar_candidato(identificacion, sin_deriva=True),
        ventana_previa_1s=ajustar_candidato([(a[a>=-1], b[a>=-1], w[a>=-1], u) for a,b,w,u in identificacion]),
        excluir_ultimo_post=ajustar_candidato([(a[:-1],b[:-1],w[:-1],u) for a,b,w,u in identificacion]))
    marcas = {n: diagnostico_marcas(datos/n, info['origen_s']) for n,info in zip(
        rutas['identificacion']+rutas['validacion'], auditoria)}
    diag = dict(intervalo_mediano_s=dt, perfiles_sse=perfiles_resultado,
                restricciones_tau=restricciones, sensibilidad=sensibilidad, marcas=marcas,
                advertencia='Perfiles y sd locales descriptivos; pocos ensayos y errores correlacionados, sin IC frecuentista defendible.')
    resumen = []
    for nombre,p in modelos.items():
        row = dict(modelo=nombre, n_parametros=p['parametros_libres'], dominio='U0.25' if nombre=='M5' else 'U0.25 y U0.50',
                   K=p.get('K'), K_025=p.get('K_0.25'), K_050=p.get('K_0.5'), tau_s=p['tau'], L_s=p['L'],
                   deriva_rad_s2=p['deriva'], validado=False)
        for grupo,r in resultados[nombre].items():
            row.update({f'{grupo}_{k}':v for k,v in r['conjunto'].items()})
            row.update({f'{grupo}_ventana_{k}':v for k,v in r['conjunto_toda_ventana'].items()})
        resumen.append(row)
    with (salida/'resumen_modelos.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(resumen[0])); writer.writeheader(); writer.writerows(resumen)
    guardar_json(salida/'parametros_modelos.json', modelos)
    guardar_json(salida/'diagnostico_identificabilidad.json', diag)
    guardar_json(salida/'auditoria_intervalos.json', auditoria)
    guardar_json(salida/'manifest_originales.json', originales)
    comparacion = dict(validado=False, ganancias_fisicas_autorizadas=False,
        validacion_usada_para_seleccion=True, referencia_original=dict(ajuste=ref, validacion=val_ref),
        versiones=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__, matplotlib=matplotlib.__version__),
        protocolo='OLS no ponderado, medias por intervalo; ajuste con base libre por ensayo; selección anclada sólo a tramo previo, dinámica congelada. Métricas principales sólo posteriores, M1 en soporte corregido; referencia original aparte.',
        archivos=rutas, resultados=resultados)
    comparacion['sha256_fuentes']={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((ROOT/'scripts/python').glob('*.py'))}
    guardar_json(salida/'comparacion_modelos.json', comparacion)
    graficar(salida, grupos, rutas, modelos, resultados, diag, auditoria, datos)
    informes(salida, resumen, modelos, comparacion, diag, auditoria)
    if inventario(datos, salida) != originales:
        raise RuntimeError('Cambió un archivo original durante el análisis')
    return comparacion


def graficar(salida, grupos, rutas, modelos, resultados, diag, auditoria, datos):
    carpeta = salida/'graficas'
    def save(fig, nombre):
        fig.tight_layout(); fig.savefig(carpeta/nombre, dpi=170); plt.close(fig)
    for grupo, ensayos in grupos.items():
        fig, axes = plt.subplots(2,2,figsize=(13,8))
        for i, (e,nombre) in enumerate(zip(ensayos,rutas[grupo])):
            a,b,w,u=e; ax=axes[0,i]; er=axes[1,i]
            ax.errorbar((a+b)/2,w,xerr=(b-a)/2,fmt='k.',label='Real nominal; barra=intervalo físico',alpha=.7)
            for modelo, p in modelos.items():
                if modelo=='M5' and u!=.25: continue
                idx=0 if modelo=='M5' else i
                pred=predecir(p,e,p[f'base_{idx}'] if grupo=='identificacion' else None)
                ax.plot((a+b)/2,pred,'--',label=modelo,lw=1)
                post=a>=0
                er.plot(((a+b)/2)[post],(pred-w)[post],'.--',label=modelo)
            ax.set(title=f'{grupo} U{u:.2f}',ylabel='ω nominal [rad/s]',xlabel='t desde ESCALON [s]')
            er.axhline(0,color='k',lw=.7);er.set(xlabel='t [s]',ylabel='Predicción - real [rad/s]')
            ax.legend(fontsize=7,ncol=2); er.grid(alpha=.3)
        fig.suptitle('Predicciones promediadas por intervalo; líneas discontinuas sólo guías visuales')
        save(fig,f'modelos_residuos_{grupo}.png')
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for ax,met in zip(axes,('rmse','mae')):
        x=np.arange(len(modelos)); names=list(modelos)
        for j,g in enumerate(('identificacion','seleccion')):
            ax.bar(x+(j-.5)*.35,[resultados[n][g]['conjunto'][met] for n in names],.35,label=g)
        ax.set(xticks=x,xticklabels=names,ylabel=f'{met.upper()} [rad/s]')
        ax.legend();ax.set_title('M5 sólo U0.25; otros ambos niveles')
    save(fig,'metricas.png')
    fig,axes=plt.subplots(1,3,figsize=(13,4))
    for ax,(nombre,puntos) in zip(axes,diag['perfiles_sse'].items()):
        ax.plot([p['valor'] for p in puntos],[p['sse'] for p in puntos],'.-')
        ax.axvline(modelos['M1c'][nombre],color='k',ls='--');ax.set(xlabel=nombre,ylabel='SSE perfilada identificación')
        if nombre=='tau':ax.set_xscale('log');ax.axvline(diag['intervalo_mediano_s'],color='r',ls=':',label='mediana sensor');ax.legend()
    save(fig,'sensibilidad_K_tau_L.png')
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    r=diag['restricciones_tau']; xx=[v['tau_min'] for v in r]
    axes[0].plot(xx,[v['parametros']['sse'] for v in r],'.-',label='SSE ID')
    axes[0].set(xscale='log',xlabel='Tau mínima impuesta [s]',ylabel='SSE');axes[0].legend()
    axes[1].plot(xx,[v['seleccion']['rmse'] for v in r],'.-',label='RMSE selección')
    axes[1].set(xscale='log',xlabel='Tau mínima [s]',ylabel='rad/s');axes[1].legend()
    save(fig,'influencia_restricciones.png')
    fig,axes=plt.subplots(2,2,figsize=(12,8))
    for ax,(nombre,d) in zip(axes.flat,diag['marcas'].items()):
        for phase, periods in d['periodos_por_fase_s'].items():
            ax.scatter([int(phase)]*len(periods),np.array(periods)*1000,s=18)
        ax.set(title=Path(nombre).stem, xlabel='Fase relativa (pulsos mod 8)',ylabel='Periodo previo [ms]',xticks=range(8))
    save(fig,'diagnostico_marcas.png')
    fig,axes=plt.subplots(1,2,figsize=(12,4))
    for ax,u in zip(axes,(.25,.5)):
        for grupo,ensayos in grupos.items():
            for e,nombre in zip(ensayos,rutas[grupo]):
                if e[3]!=u:continue
                a,b,w,_=e; base=np.mean(w[b<=0]);
                ax.scatter((a+b)/2,w-base,label=f'{grupo} nominal',s=20)
                d=diag['marcas'][nombre]['grupos_moviles_solapados_8_marcas']
                ax.plot([p['t_s'] for p in d],[p['w_rad_s']-base for p in d],':',label=f'{grupo}: grupo 8 (visual)')
        ax.axvline(0,color='k');ax.set(title=f'U{u:.2f}',xlabel='t [s]',ylabel='ω - media previa [rad/s]');ax.legend(fontsize=7)
    save(fig,'respuestas_variabilidad.png')
    fig,axes=plt.subplots(2,2,figsize=(12,7))
    for ax,info in zip(axes.flat,auditoria):
        m,_=leer_ensayo(datos/info['archivo']);o=info['origen_s']
        fresh=[r for r in m if r['nueva']];bound=[r for r in m if r['cota'] and np.isfinite(r['w'])]
        ax.scatter([r['t_pulso']-o for r in fresh],[r['w'] for r in fresh],s=12,label='Nueva nominal (incluye excluidas)')
        ax.scatter([r['t']-o for r in bound],[r['w'] for r in bound],marker='v',facecolors='none',edgecolors='r',label='Cota, nunca ajuste')
        ax.set(xlim=(-2,1.2),xlabel='t [s]',ylabel='ω [rad/s]',title=Path(info['archivo']).stem)
        ax.axvline(0,color='k',ls=':');ax.legend(fontsize=7)
    save(fig,'mediciones_cotas.png')


def informes(salida, resumen, modelos, comparacion, diag, auditoria):
    # Se completa con interpretación técnica estable, y valores calculados.
    tabla='| Modelo | K | Tau s | L s | RMSE ID post | MAE ID post | RMSE selección | MAE selección |\n|---|---:|---:|---:|---:|---:|---:|---:|\n'
    for r in resumen:
        k=f"{r['K']:.4f}" if r['K'] is not None else f"{r['K_025']:.4f}/{r['K_050']:.4f}" if r['K_025'] else '—'
        tabla+=f"| {r['modelo']} | {k} | {r['tau_s']:.5f} | {r['L_s']:.5f} | {r['identificacion_rmse']:.4f} | {r['identificacion_mae']:.4f} | {r['seleccion_rmse']:.4f} | {r['seleccion_mae']:.4f} |\n"
    detalle='\n'.join(f"- `{a['archivo']}`: original {a['conteos_identificador_original']}; físico {a['conteos_fisicos']}; recuperados {[(d['pulso'], d['motivo']) for d in a['recuperados']]}." for a in auditoria)
    ref=comparacion['referencia_original']
    res=comparacion['resultados']
    par=modelos['M1c']
    tau_ext=diag['perfiles_sse']['tau']
    inicio_tau,fin_tau=tau_ext[0],tau_ext[-1]
    minimo_sse=min(v['sse'] for v in tau_ext)
    fila_m6=modelos['M6']
    hallazgos=f'''La extracción corregida recupera tres periodos posteriores (uno en cada
captura salvo selección U0.50) y uno previo en selección U0.50. Quedan sólo
15 observaciones post de identificación y 14 de selección, repartidas en dos niveles.

M0 obtiene RMSE selección {res['M0']['seleccion']['conjunto']['rmse']:.4f} rad/s,
menor que M1c ({res['M1c']['seleccion']['conjunto']['rmse']:.4f}) y M6
({res['M6']['seleccion']['conjunto']['rmse']:.4f}). Esto NO demuestra ausencia de
efecto del freno: muestra que agregar esta forma dinámica no mejora la predicción
entre las repeticiones disponibles. En U0.50 M1c tiene RMSE
{res['M1c']['seleccion']['ensayos'][1]['metricas']['rmse']:.4f} y ACF1 por pulso
{res['M1c']['seleccion']['ensayos'][1]['acf1_por_pulso']:.3f}; la estructura del error
es grande y persistente, no ruido blanco pequeño.

M1c estima Tau={par['tau']:.5f} s, inferior a la mediana sensor
{diag['intervalo_mediano_s']:.3f} s. M3, con un parámetro menos, tiene SSE de
identificación {modelos['M3']['sse']:.6f}, frente a {par['sse']:.6f} de M1c:
la mejora es de sólo {100*(modelos['M3']['sse']-par['sse'])/modelos['M3']['sse']:.3f}%.
No se justifica identificar una dinámica rápida completa con esa diferencia.

Más aún, al reoptimizar K,L,d y bases, Tau={inicio_tau['valor']:.6g} s produce
SSE={inicio_tau['sse']:.6f} y Tau={fin_tau['valor']:.6g} s produce
SSE={fin_tau['sse']:.6f}, sólo {100*(fin_tau['sse']/minimo_sse-1):.3f}% sobre el mínimo.
En este último caso K={fin_tau['K']:.2f}. Por tanto tampoco se excluye una
dinámica lenta con ganancia enorme por falta de régimen final. No es correcto
concluir únicamente que Tau es rápida: K,Tau y L son globalmente ambiguos.
M2 alcanza el techo numérico Tau≈{modelos['M2']['tau']:.2f} s y
K≈{modelos['M2']['K']:.2f}; a tiempos cortos sólo se observa una combinación
aproximada K/Tau, no esa ganancia estacionaria.

M4 termina en la cota Tau={modelos['M4']['tau']:.3f} s sin resolver la selección;
imponer resolución no crea información. La sensibilidad al retirar el último
periodo de cada captura lleva a K≈{diag['sensibilidad']['excluir_ultimo_post']['K']:.1f}
y Tau≈{diag['sensibilidad']['excluir_ultimo_post']['tau']:.2f} s. Estos valores
extremos son diagnósticos de falta de información, no parámetros utilizables.

M6 estima K_025={fila_m6['K_0.25']:.3f} y K_050={fila_m6['K_0.5']:.3f},
equivalentes a caídas asintóticas {fila_m6['K_0.25']*.25:.3f} y
{fila_m6['K_0.5']*.5:.3f} rad/s. La caída estimada menor para el nivel mayor
contradice una ley proporcional simple, pero no distingue no linealidad de
repetibilidad, historial o contacto. M5 reduce error de ajuste local pero su
RMSE selección U0.25 {res['M5']['seleccion']['conjunto']['rmse']:.4f} no mejora
el de M3 en ese mismo nivel ({res['M3']['seleccion']['ensayos'][0]['metricas']['rmse']:.4f}).
No hay evidencia para preferir su mayor complejidad.
'''
    tabla_bases='| Captura | Media previa rad/s | Base lineal t=0 rad/s | Deriva previa rad/s² | SD previa rad/s | CV fases |\n|---|---:|---:|---:|---:|---:|\n'
    for n,d in diag['marcas'].items():
        tabla_bases+=f"| {Path(n).stem} | {d['base_previa_sin_deriva']:.4f} | {d['base_previa_lineal_rad_s']:.4f} | {d['deriva_previa_lineal_rad_s2']:.4f} | {d['dispersion_previa_rad_s']:.4f} | {d['cv_medias_fase']:.3f} |\n"
    texto=f'''# Auditoría y comparación V3.6

Ningún candidato se considera validado. No hay ganancias físicas autorizadas.
Las capturas de validación ya se usaron antes y aquí intervienen en selección;
se necesita una confirmación nueva e independiente después de fijar metodología y modelo.

## Reproducción

Desde `D:\\Progra\\CentrosDeMesa\\Proyecto3_ASM_entrega\\Proyecto3` en PowerShell:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
& ..\\build\\venv\\Scripts\\python.exe scripts\\python\\comparar_modelos.py
& ..\\build\\venv\\Scripts\\python.exe -m pytest tests -q -p no:cacheprovider --basetemp=..\\build\\pytest_comparacion --junitxml=..\\build\\comparacion-tests.xml
```

Dependencias y versiones usadas: `{comparacion['versiones']}`. Sólo numpy, scipy,
matplotlib para comparar; pytest y control para regresiones existentes.
La salida se regenera únicamente en `comparacion_modelos`; nunca sobre los originales.
`manifest_originales.json` conserva tamaños y SHA256 de evidencia CSV/TXT/JSON,
incluidos históricos y abortados. Sólo las cuatro rutas de condiciones entran al ajuste/evaluación.
`auditoria_intervalos.json` enumera cada intervalo nuevo con su fila, pulso y decisión.

## Corrección metodológica separada

`preparar_fisico` no modifica lector, auditor, identificador ni validador originales.
Reconstruye fin=(t_us-edad_us)/1e6 e inicio=fin-periodo_us/1e6.
Usa ESCALON exacto, WARM y RELEASE de PILOTO_EVENT. El PWM sostenido debe ser 110,
PPR8, entradas coherentes y registro íntegro. Excluye cotas, inválidas, repetidos,
cruces del escalón y liberación. Sólo se usan dos segundos previos y frenado observado.
No se imputan datos ni se toman cotas como velocidad.

El filtro original actualiza `segmento` al timestamp de la fila ante cambios de
estado/u/PWM. El primer periodo completo posterior puede comenzar entre ESCALON
y esa primera fila: lo descarta pese a no cruzar ninguna orden. También rechaza un
periodo previo completo recibido por primera vez en una fila ACTIVE. Son dos
problemas distintos: frontera de segmento por fila y clasificación por estado de fila.
Las diferencias exactas son:

{detalle}

Los conteos originales del auditor y del identificador coinciden en estas cuatro
capturas. Ambos comparten la exclusión indebida; no son evidencias independientes.
El nuevo método no recupera los intervalos que sí cruzan el escalón.
El evento ESCALON precede ACTIVE unos 0.2 ms: es una marca de orden al servo,
no de contacto o fuerza. La resolución efectiva del sensor tampoco es 1 us:
el muestreo del firmware es 1 ms, aunque los relojes se registren en microsegundos.
El reloj t_ms tiene cuantización y origen ligeramente diferente; no se mezcla con t_us.
Los errores máximos de reloj, redondeo de w, edad y cotejo TXT constan en la auditoría JSON.
RELEASE se registra después de ordenar motor=0 y servo libre; su timestamp no
acota con exactitud de microsegundos la orden anterior ni el movimiento mecánico.
Ningún periodo aceptado termina cerca de esa frontera en las cuatro capturas:
el último está al menos unos 70 ms antes. No se recupera un intervalo que cruce
la liberación usando la etiqueta de una fila posterior.

## Ecuaciones y protocolo

ω_i = b_j - d (a_i+b_i)/2 - A(u_j) F_i(Tau,L),
F_i = integral de [1-exp(-(t-L)/Tau)] H(t-L) en [a_i,b_i] dividida por (b_i-a_i).
Con Tau=0, F_i es la fracción del intervalo posterior a L. Unidades: ω,b,K en
rad/s (K por unidad adimensional u), d en rad/s², Tau,L en segundos.
El promedio de velocidad concuerda con Δθ/Δt sólo bajo marcas equiespaciadas.
No corresponde a una velocidad instantánea en el timestamp de la fila.

- M0: A=0; sólo bases y deriva compartida. Referencia sin efecto del freno.
- M1: G(s)=-K exp(-Ls)/(Tau s+1), ajuste y extracción originales.
- M1c: misma estructura, extracción física corregida; control de comparabilidad.
- M2: G(s)=-K/(Tau s+1), L=0; deriva común explícita.
- M3: G(s)=-K exp(-Ls). Aproximación observacional, no dinámica física completa.
- M4: M1c con Tau≥mediana de intervalos ({diag['intervalo_mediano_s']:.6f} s).
  Es una hipótesis de resolución para sensibilidad; no demuestra Tau≥esa cota.
- M5: M1c exclusivamente U0.25. Una captura de ajuste y una de selección:
  no separa ley de ganancia, zona muerta, estado mecánico ni reproducibilidad.
- M6: A(u)=K_025 u o K_050 u, Tau,L,d comunes. Sólo dos ganancias locales;
  no se ajusta un polinomio ni se interpola/extrapola a niveles no medidos.

K≥0, d≥0, bases≥0; d también se estudia sin restricción y a cero en diagnóstico.
No hay una captura U0 sin freno después de t=0: d es una aproximación de tendencia
previa compartida, que puede absorber variación del motor/sensor, no fricción demostrada.
Las bases de identificación son parámetros libres; la selección usa sólo medias
previas corregidas por d, sin actualizar parámetros dinámicos con el tramo posterior.
OLS pesa cada observación igual. RMSE ponderado por tiempo se exporta como sensibilidad,
sin asumir una ley de varianza conocida. Multinicios y todos sus SSE se guardan.
Tau tiene límite numérico 100 veces la ventana post más corta; alcanzar ese
extremo significa dinámica lenta no resuelta, nunca estimación física confirmada.
L está entre 0 y la última observación común: retardos mayores no son observables.

## Resultados

{tabla}

{hallazgos}

Estimaciones de fondo usando únicamente los dos segundos previos (diagnósticas,
no actualizan el ajuste ni prueban deriva física):

{tabla_bases}

M5 no compite directamente con el RMSE conjunto de ambos niveles. Las métricas
principales usan sólo intervalos post completos corregidos, también para M1;
su ajuste se mantiene original. MAE/RMSE/max/sesgo/R², duración, n y series por
ensayo están en CSV/JSON. R² agregado mezcla bases y niveles; no prueba capacidad
causal y puede ser negativo en ventanas cortas. Revisar también R² por ensayo.
No se estableció un umbral experimental de aceptación de error de control.

Referencia original reproducida con el código existente: RMSE ajuste completo
{ref['ajuste']['rmse_ajuste_rad_s']:.12f}, RMSE selección original
{ref['validacion']['rmse_conjunto_rad_s']:.12f} rad/s. Estos soportes difieren de
la tabla; ambos se conservan en `comparacion_modelos.json`.

## Identificabilidad, residuos y sensor

El jacobiano se calcula conjunto (dinámica, deriva, bases) y se normaliza por
columnas. Rango, singulares, condición y desviaciones locales están en parámetros.
Una condición finita sólo describe curvatura local, no evidencia física ni
unicidad global. M1 conserva además su condición libre original; el jacobiano
condicional de la reproducción con Tau,L fijos no es comparable al libre.
Las desviaciones iid son orientativas: errores correlacionados, pocas repeticiones,
restricciones activas y modelo imperfecto impiden IC fiables.

Los perfiles K,Tau,L reoptimizan el resto sólo con identificación; las curvas SSE
no son intervalos de confianza. La exploración de cota Tau, deriva firmada/cero,
ventana previa de 1 s y exclusión del último periodo post se guarda completa.
Esto permite detectar dependencia de pocos periodos finales y del límite impuesto.
No se escoge una cota porque reduzca el error en selección.

ACF1 por pulso y Durbin-Watson se exportan por ensayo; separación temporal irregular,
6–8 observaciones post y periodicidad de marcas impiden pruebas asintóticas fiables.
Las gráficas de residuos muestran estructura temporal; deben inspeccionarse junto
con la recuperación/no monotonicidad de U0.50, incompatible con asumir sin más
una respuesta monótona de primer orden más tendencia lineal.

El gráfico de fases usa periodos previos agrupados por contador módulo 8. Una
modulación repetida es compatible con separación angular desigual, excentricidad
o perturbación periódica; estos datos no permiten atribuirla exclusivamente a
geometría. El contador no es un índice angular absoluto entre capturas. No se
calibran ángulos usando el frenado ni se cambian las protecciones.
Grupos móviles de ocho periodos se muestran sólo como diagnóstico: su velocidad
media 2π/suma(periodos) requiere una vuelta y pierde resolución temporal; están
solapados y no son nuevas mediciones independientes. La corta ventana post no
contiene varias vueltas para resolver simultáneamente transitorio y periodicidad.

Los polos de primer orden son -1/Tau<0; M3 es BIBO estable para ganancia/retardo
finitos y M0 tiene transferencia nula del freno. Esta estabilidad de las
transferencias no garantiza estabilidad del lazo cerrado. La deriva es una
tendencia externa local ilimitada, no una planta estable global ni ley para extrapolar.

## Alcance y decisión

No hay evidencia suficiente para recomendar una función de transferencia como
planta de diseño físico. M1c es referencia metodológica, M3 una alternativa
parsimoniosa si la dinámica rápida queda sin resolver y M5 una hipótesis local
exploratoria. M6 permite explorar diferencias por nivel, pero una sola captura
por nivel en ajuste confunde no linealidad con repetibilidad/estado inicial.
El menor RMSE en selección no resuelve estas limitaciones.
El dominio observado es sólo PWM110, PPR8, freno sostenido ~1 s, U0.25/U0.50
y velocidades realmente registradas (la consigna 100 rpm no es la velocidad medida).
No cubre U0.75, otros PWM, parada completa ni rampas largas.

## Revisión de herramientas existentes

`leer_ensayo.py`: conversión de unidades y descarte de cota/invalidación correctos
para estas capturas; integridad detecta eventos de fallo, saltos de contador,
secuencia, reloj y pérdidas. La autoridad del CSV evita contaminación por eventos
externos del TXT. El nuevo extractor añade correspondencia de periodo y pulsos.
`identificar_modelo.py`/`validar_modelo.py`: comparten extracción y promedio
analítico; base libre en ajuste y anclaje previo en selección son protocolos
distintos explícitos. El defecto de segmentación no requiere modificar el firmware.
`auditar_captura.py`: usa misma frontera de fila defectuosa, conservada como referencia.
`disenar_controlador.py`: sólo simulación, P/PI y PID si hay segundo polo; usa
retardo efectivo con Ts/2 y medio periodo del sensor. La simulación idealiza marcas
uniformes, ignora deriva y no representa variación entre repeticiones. No se ejecutó
para derivar ganancias con esta planta no defendida.
`scripts/matlab/disenar_controlador.m`: usa planta supuesta si falta archivo MAT,
parámetros físicos de tarea, Ts uniforme y PWM apagado en la simulación mecánica;
no constituye validación V3.6 sostenida. No se ejecutó ni se modificó.
`ajustar_pulsos.py` y `comprobar_piloto.py` son análisis históricos de motor cortado,
no ajuste para estos cuatro ensayos sostenidos. `metricas.m` y `comparar_ensayos.m`
usan referencia de rampa/corte, no la predicción de la planta sostenida aquí comparada.

Las pruebas sintéticas son datos artificiales de software etiquetados como tales;
nunca se incorporan a los resultados experimentales.
'''
    (salida/'INFORME_COMPARACION_MODELOS.md').write_text(texto,encoding='utf-8')
    (salida/'RECOMENDACION_CONTROLADOR.md').write_text('''# Recomendación para el controlador V3.6

No avanzar a sintonía física P/PI/PID con estas capturas. Ningún modelo queda
validado; no se generan ganancias ni se habilita el PID físico.
Sí puede avanzarse a especificar requisitos y simulaciones de incertidumbre
offline, sin atribuirles validación experimental.

1. Fijar primero la reconstrucción por eventos y diagnosticar el sensor. Medir
   separación de ocho marcas contra una referencia angular/encoder externo,
   conservando siempre periodo bruto y protecciones. No calibrar con el ajuste.
2. Capturar en una futura campaña autorizada referencias U0 durante la misma
   ventana posterior, para separar deriva de efecto del freno; repetir U0.25 y
   U0.50 varias veces (al menos cinco como punto de partida, no garantía estadística),
   alternando orden y documentando temperatura, posición/contacto y velocidad inicial.
3. Tras evaluar límites seguros, observar más tiempo con varios periodos después
   del supuesto retardo y varias vueltas en régimen; no ampliar duración por este
   informe automáticamente. La ventana de 1 s deja muy poco tramo tras L~0.65 s.
4. Para resolver Tau menor que ~0.1 s hace falta una referencia más rápida y
   geométricamente conocida. Más filas USB o Ts=20 ms no crean mediciones nuevas.
   A baja velocidad el periodo crece; la retención y el promedio introducen edad
   variable. El promedio de ocho marcas mejora geometría a costa de casi una vuelta
   de demora y no es una solución automática para realimentación rápida.
5. Fijar estructura, método y criterios de aceptación antes de reservar nuevas
   capturas independientes. Esta validación ya participa en selección. Exigir
   reproducibilidad, residuos sin estructura explicable y error compatible con
   requisitos de seguimiento/seguridad que todavía deben definirse.

Sólo se conocen dos niveles, en PWM110 y velocidades previas efectivas cercanas
a las capturadas, no todo el rango indicado por la consigna de 100 rpm. M5 se
restringe estrictamente a U0.25. M6 no permite afirmar ley continua ni extrapolar
a U0.75. Una única captura de ajuste por nivel no distingue bien no linealidad,
histéresis, cambios de contacto y variabilidad experimental.

Cuando exista evidencia suficiente, comparar P y PI en una familia de plantas
con incertidumbre en ganancia, retardo, dinámica y sensor, incluyendo saturación,
acción unilateral del freno, antiwindup y edad variable de la medida. P puede
ser simple pero dejar error estacionario; PI puede eliminarlo en el rango
alcanzable y requiere evaluar saturación. PID completo no se justifica por
estos datos: la derivada amplifica la modulación de marcas, y no hay evidencia
de polos adicionales identificables. El retardo aporta fase -ωL y limita ancho
de banda y estabilidad; sustituir Tau por la resolución del sensor no elimina L.

Conviene estudiar robustez frente a familias de plantas y limitar banda de
control después de caracterizar la incertidumbre. No afirmar que un diseño
robusto ya tiene garantías sin un conjunto de incertidumbre sustentado.
No aplicar automáticamente SIMC con la Tau subresuelta ni sumar retardos de
medición dos veces: aquí el predictor ya promedia por intervalo, mientras que
el lazo real además recibe cada promedio al cierre y lo retiene hasta otra marca.
''',encoding='utf-8')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--datos',type=Path,default=ROOT/'datos/modelado_v36')
    p.add_argument('--salida',type=Path)
    p.add_argument('--cierre',action='store_true',help='Reevaluar cohortes y recuperación; conserva la comparación anterior')
    args=p.parse_args()
    if args.cierre:
        from analisis_cierre_v36 import ejecutar_cierre
        ejecutar_cierre()
        return
    salida=args.salida or args.datos/'comparacion_modelos'
    ejecutar(args.datos,salida)
    print(f'Comparación offline guardada en {salida}; ningún modelo validado.')


if __name__=='__main__':
    main()
