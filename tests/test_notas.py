"""Tests de GET /me/notas: las calificaciones del alumno."""
import pytest

import app as app_module
from gradebook_api import db, cache, registro
from gradebook_api.services import auth as auth_service
from gradebook_api.services.notas import cargar, mis_notas, notas_de
from gradebook_api.utils import generar_token


EVAL = {'id': 7, 'nombre': 'Parcial', 'modalidad': 'individual',
        'criterio': 'nota', 'cursada_id': 1}
EVAL_GRUPAL = {'id': 8, 'nombre': 'TP Backend', 'modalidad': 'grupal',
               'criterio': 'aprobado_desaprobado', 'cursada_id': 1}
INSTANCIA = {'id': 3, 'numero': 1, 'nombre': '1er parcial', 'fecha': '2026-10-05'}
CORRECTOR = {'id': 2, 'nombre': 'Ana', 'apellido': 'Gomez'}


def _nota(**extra):
    return {'id': 1, 'nota': 7.5, 'estado': None, 'observaciones': 'Bien',
            'corregido_at': '2026-10-10', 'corrector': CORRECTOR,
            'instancia': {**INSTANCIA, 'evaluacion': EVAL}, **extra}


@pytest.fixture
def client():
    app_module.app.config['TESTING'] = True
    return app_module.app.test_client()


@pytest.fixture(autouse=True)
def _cache_desactivado(monkeypatch):
    monkeypatch.setattr(cache, 'obtener', lambda clave: None)
    monkeypatch.setattr(cache, 'guardar', lambda clave, valor, ttl: None)
    monkeypatch.setattr(cache, 'invalidar', lambda *claves: None)


@pytest.fixture
def permitir_todo(monkeypatch):
    monkeypatch.setattr(auth_service, 'tiene_permiso', lambda payload, codigo: True)


@pytest.fixture
def espiar_registro(monkeypatch):
    llamadas = []
    monkeypatch.setattr(registro, 'registrar', lambda *args, **kwargs: llamadas.append((args, kwargs)))
    return llamadas


def _auth(tipo='estudiante'):
    return {'Authorization': f'Bearer {generar_token(4, tipo, "usuario", "a@fi.uba.ar")}'}


def test_mis_notas_individuales_y_de_equipo(monkeypatch):
    monkeypatch.setattr(db, 'notas_de_estudiante', lambda estudiante_id: [_nota()])
    monkeypatch.setattr(db, 'grupos_de_estudiante', lambda estudiante_id: [
        {'grupo': {'id': 9, 'evaluacion_id': 8, 'nombre': 'Halcones'}},
    ])
    monkeypatch.setattr(db, 'notas_grupo_de_grupos', lambda grupo_ids: [
        _nota(grupo_id=9, nota=None, estado='aprobado',
              instancia={**INSTANCIA, 'evaluacion': EVAL_GRUPAL}),
    ])

    resultado = mis_notas(4)
    individuales, de_equipo = resultado['notas']

    assert len(resultado['notas']) == 2
    assert individuales['equipo'] is None
    assert individuales['evaluacion']['nombre'] == 'Parcial'
    assert individuales['nota'] == 7.5
    assert individuales['corrector'] == CORRECTOR
    assert de_equipo['equipo'] == {'id': 9, 'nombre': 'Halcones'}
    assert de_equipo['estado'] == 'aprobado'


def test_mis_notas_descarta_nota_de_equipo_de_otra_evaluacion(monkeypatch):
    """Una nota_grupo solo cuenta si la instancia es de la evaluación del equipo."""
    monkeypatch.setattr(db, 'notas_de_estudiante', lambda estudiante_id: [])
    monkeypatch.setattr(db, 'grupos_de_estudiante', lambda estudiante_id: [
        {'grupo': {'id': 9, 'evaluacion_id': 8, 'nombre': 'Halcones'}},
    ])
    monkeypatch.setattr(db, 'notas_grupo_de_grupos', lambda grupo_ids: [
        _nota(grupo_id=9, instancia={**INSTANCIA, 'evaluacion': EVAL}),
    ])

    assert mis_notas(4)['notas'] == []


def test_mis_notas_sin_notas(monkeypatch):
    monkeypatch.setattr(db, 'notas_de_estudiante', lambda estudiante_id: [])
    monkeypatch.setattr(db, 'grupos_de_estudiante', lambda estudiante_id: [])
    monkeypatch.setattr(db, 'notas_grupo_de_grupos', lambda grupo_ids: [])

    assert mis_notas(4) == {'notas': []}


def test_get_me_notas_200(client, monkeypatch):
    monkeypatch.setattr(db, 'notas_de_estudiante', lambda estudiante_id: [_nota()])
    monkeypatch.setattr(db, 'grupos_de_estudiante', lambda estudiante_id: [])
    monkeypatch.setattr(db, 'notas_grupo_de_grupos', lambda grupo_ids: [])

    respuesta = client.get('/gradebook_api/me/notas', headers=_auth())

    assert respuesta.status_code == 200
    notas = respuesta.get_json()['notas']
    assert notas[0]['evaluacion']['nombre'] == 'Parcial'
    assert notas[0]['instancia']['nombre'] == '1er parcial'
    assert notas[0]['instancia']['fecha'] == '2026-10-05'
    assert notas[0]['corrector']['apellido'] == 'Gomez'


def test_get_me_notas_docente_403(client):
    respuesta = client.get('/gradebook_api/me/notas',
                           headers=_auth(tipo='docente'))

    assert respuesta.status_code == 403


# ---------------------------------------------------------------
# GET /instancias/{id}/notas — vista docente (alumnos o equipos + nota)
# ---------------------------------------------------------------

INSTANCIA_FILA = {'id': 3, 'evaluacion_id': 7, 'numero': 1,
                  'nombre': '1er parcial', 'fecha': '2026-10-05', 'estado': 'abierta'}


def _mock_instancia(monkeypatch, evaluacion):
    monkeypatch.setattr(db, 'obtener_instancia', lambda instancia_id: INSTANCIA_FILA)
    monkeypatch.setattr(db, 'obtener_evaluacion', lambda evaluacion_id: evaluacion)


def test_notas_de_instancia_individual(monkeypatch):
    _mock_instancia(monkeypatch, EVAL)
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [
        {'estudiante_id': 4, 'estudiantes': {'id': 4, 'padron': '105183', 'nombre': 'L', 'apellido': 'C'}},
        {'estudiante_id': 5, 'estudiantes': {'id': 5, 'padron': '115142', 'nombre': 'V', 'apellido': 'G'}},
    ])
    monkeypatch.setattr(db, 'notas_de_instancia', lambda instancia_id: [
        {'estudiante_id': 4, 'nota': 8.5, 'estado': None, 'observaciones': 'Bien',
         'corrector': CORRECTOR, 'corregido_at': '2026-10-10'},
    ])

    resultado = notas_de(3)
    con_nota, pendiente = resultado['items']

    assert resultado['evaluacion']['nombre'] == 'Parcial'
    assert resultado['instancia']['nombre'] == '1er parcial'
    assert con_nota['nota'] == 8.5 and con_nota['corrector'] == CORRECTOR
    assert pendiente['estudiante']['id'] == 5 and pendiente['nota'] is None


def test_notas_de_instancia_grupal(monkeypatch):
    _mock_instancia(monkeypatch, EVAL_GRUPAL)
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [
        {'id': 9, 'evaluacion_id': 8, 'numero': 1, 'nombre': 'Halcones'},
    ])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [
        {'grupo_id': 9, 'estudiantes': {'id': 4, 'padron': '1', 'nombre': 'L', 'apellido': 'C'}},
    ])
    monkeypatch.setattr(db, 'notas_grupo_de_instancia', lambda instancia_id: [
        {'grupo_id': 9, 'nota': None, 'estado': 'aprobado', 'observaciones': None,
         'corrector': None, 'corregido_at': '2026-10-10'},
    ])

    item = notas_de(3)['items'][0]

    assert item['equipo']['nombre'] == 'Halcones'
    assert len(item['equipo']['integrantes']) == 1
    assert item['estado'] == 'aprobado'


def test_cargar_individual_upsert_y_audita(monkeypatch, espiar_registro):
    upserts = []
    _mock_instancia(monkeypatch, EVAL)
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [
        {'estudiante_id': 4, 'estudiantes': {}},
    ])
    monkeypatch.setattr(db, 'notas_de_instancia', lambda instancia_id: [])
    monkeypatch.setattr(db, 'upsert_nota',
                        lambda iid, eid, cid, datos: upserts.append((eid, cid, datos)))
    monkeypatch.setattr(db, 'obtener_estudiante_por_id', lambda estudiante_id: {
        'id': estudiante_id, 'nombre': 'Ana', 'apellido': 'Gomez',
    })

    resultado = cargar(3, {'notas': [{'estudiante_id': 4, 'nota': 7,
                                    'observaciones': 'Ok'}]}, corrector_id=2)

    assert upserts == [(4, 2, {'nota': 7, 'estado': None, 'observaciones': 'Ok'})]
    descripcion = espiar_registro[0][0][1]
    assert 'la nota 7' in descripcion and '"Gomez, Ana"' in descripcion
    assert espiar_registro[0][1]['detalle']['entradas'] == [
        {'tipo': 'estudiante', 'id': 4, 'corrector_id': 2,
         'nota': 7, 'estado': None, 'observaciones': 'Ok'},
    ]
    assert 'items' in resultado


def test_cargar_grupal_valida_estado_y_grupo(monkeypatch):
    upserts = []
    _mock_instancia(monkeypatch, EVAL_GRUPAL)
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [
        {'id': 9, 'evaluacion_id': 8, 'numero': 1, 'nombre': 'Halcones'},
    ])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [])
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [])
    monkeypatch.setattr(db, 'notas_grupo_de_instancia', lambda instancia_id: [])
    monkeypatch.setattr(db, 'upsert_nota_grupo',
                        lambda iid, gid, cid, datos: upserts.append((gid, datos)))

    cargar(3, {'notas': [{'grupo_id': 9, 'estado': 'aprobado'}]}, corrector_id=2)

    assert upserts == [(9, {'nota': None, 'estado': 'aprobado', 'observaciones': None})]

    with pytest.raises(ValueError):
        cargar(3, {'notas': [{'grupo_id': 99, 'estado': 'aprobado'}]}, corrector_id=2)

    with pytest.raises(ValueError):
        cargar(3, {'notas': [{'grupo_id': 9, 'estado': 'regular'}]}, corrector_id=2)


def test_cargar_grupal_acepta_nota_por_integrante(monkeypatch, espiar_registro):
    """En una grupal, `estudiante_id` carga la nota propia del integrante."""
    individuales, grupales = [], []
    _mock_instancia(monkeypatch, EVAL_GRUPAL)
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [
        {'id': 9, 'evaluacion_id': 8, 'numero': 1, 'nombre': 'Halcones'},
    ])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [
        {'grupo_id': 9, 'estudiante_id': 4, 'estudiantes': {'id': 4}},
        {'grupo_id': 9, 'estudiante_id': 5, 'estudiantes': {'id': 5}},
    ])
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [
        {'estudiante_id': 4, 'estudiantes': {}},
        {'estudiante_id': 7, 'estudiantes': {}},
    ])
    monkeypatch.setattr(db, 'upsert_nota',
                        lambda iid, eid, cid, datos: individuales.append((eid, datos)))
    monkeypatch.setattr(db, 'upsert_nota_grupo',
                        lambda iid, gid, cid, datos: grupales.append(gid))
    monkeypatch.setattr(db, 'notas_grupo_de_instancia', lambda instancia_id: [])

    cargar(3, {'notas': [
        {'estudiante_id': 4, 'estado': 'aprobado'},
        {'grupo_id': 9, 'estado': 'aprobado'},
    ]}, corrector_id=2)

    assert individuales == [(4, {'nota': None, 'estado': 'aprobado', 'observaciones': None})]
    assert grupales == [9]

    # 7 cursa pero no integra el equipo; 5 integra pero no está cursando.
    for estudiante_id in (7, 5):
        with pytest.raises(ValueError):
            cargar(3, {'notas': [{'estudiante_id': estudiante_id, 'estado': 'aprobado'}]},
                   corrector_id=2)


def test_cargar_solo_corrector_no_pisa_la_nota(monkeypatch, espiar_registro):
    """{estudiante_id, corrector_id} sin nota/estado: UPDATE parcial del corrector."""
    asignaciones = []
    _mock_instancia(monkeypatch, EVAL)
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [
        {'estudiante_id': 4, 'estudiantes': {}},
    ])
    monkeypatch.setattr(db, 'obtener_docente_por_id', lambda docente_id: {
        'id': docente_id, 'activo': True, 'nombre': 'Ana', 'apellido': 'Gomez',
    } if docente_id == 9 else {})
    monkeypatch.setattr(db, 'obtener_estudiante_por_id', lambda estudiante_id: {
        'id': estudiante_id, 'nombre': 'Luz', 'apellido': 'Perez',
    })
    monkeypatch.setattr(db, 'asignar_corrector_nota',
                        lambda iid, eid, cid: asignaciones.append((iid, eid, cid)))
    monkeypatch.setattr(db, 'notas_de_instancia', lambda instancia_id: [])

    cargar(3, {'notas': [{'estudiante_id': 4, 'corrector_id': 9}]}, corrector_id=2)

    assert asignaciones == [(3, 4, 9)]
    descripcion = espiar_registro[0][0][1]
    assert 'como corrector de "Perez, Luz"' in descripcion
    assert '"Gomez, Ana"' in descripcion

    # corrector inexistente → 400; entrada vacía (sin nota/estado/corrector) → 400
    with pytest.raises(ValueError):
        cargar(3, {'notas': [{'estudiante_id': 4, 'corrector_id': 99}]}, corrector_id=2)
    with pytest.raises(ValueError):
        cargar(3, {'notas': [{'estudiante_id': 4}]}, corrector_id=2)


def test_cargar_nota_con_corrector_explicito(monkeypatch, espiar_registro):
    """corrector_id en la entrada pisa al docente autenticado."""
    upserts = []
    _mock_instancia(monkeypatch, EVAL)
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [
        {'estudiante_id': 4, 'estudiantes': {}},
    ])
    monkeypatch.setattr(db, 'obtener_docente_por_id', lambda docente_id: {
        'id': docente_id, 'activo': True,
    })
    monkeypatch.setattr(db, 'notas_de_instancia', lambda instancia_id: [])
    monkeypatch.setattr(db, 'upsert_nota',
                        lambda iid, eid, cid, datos: upserts.append(cid))

    cargar(3, {'notas': [{'estudiante_id': 4, 'nota': 7, 'corrector_id': 9}]}, corrector_id=2)

    assert upserts == [9]


def test_cargar_instancia_cerrada_409(monkeypatch):
    _mock_instancia(monkeypatch, EVAL)
    monkeypatch.setattr(db, 'obtener_instancia',
                        lambda instancia_id: {**INSTANCIA_FILA, 'estado': 'cerrada'})

    with pytest.raises(ValueError) as error:
        cargar(3, {'notas': [{'estudiante_id': 4, 'nota': 7}]}, corrector_id=2)

    assert error.value.args[1] == 409


def test_cargar_valida_nota_del_criterio(monkeypatch):
    _mock_instancia(monkeypatch, EVAL)
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [
        {'estudiante_id': 4, 'estudiantes': {}},
    ])

    for body in ({'notas': [{'estudiante_id': 4, 'nota': 11}]},
                 {'notas': [{'estudiante_id': 4}]},
                 {'notas': [{'estudiante_id': 4, 'nota': 'ocho'}]}):
        with pytest.raises(ValueError):
            cargar(3, body, corrector_id=2)


def test_cargar_instancia_inexistente_404(monkeypatch):
    monkeypatch.setattr(db, 'obtener_instancia', lambda instancia_id: {})

    with pytest.raises(ValueError) as error:
        cargar(99, {'notas': [{'estudiante_id': 4, 'nota': 7}]}, corrector_id=2)

    assert error.value.args[1] == 404


def test_put_instancia_notas_200(client, monkeypatch, permitir_todo, espiar_registro):
    upserts = []
    _mock_instancia(monkeypatch, EVAL)
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [
        {'estudiante_id': 4, 'estudiantes': {}},
    ])
    monkeypatch.setattr(db, 'notas_de_instancia', lambda instancia_id: [])
    monkeypatch.setattr(db, 'upsert_nota',
                        lambda iid, eid, cid, datos: upserts.append(cid))

    respuesta = client.put('/gradebook_api/instancias/3/notas',
                           json={'notas': [{'estudiante_id': 4, 'nota': 7}]},
                           headers=_auth(tipo='docente'))

    assert respuesta.status_code == 200
    assert upserts == [4]


def test_calificaciones_individual_y_de_equipo(monkeypatch):
    from gradebook_api.services.notas import calificaciones_de

    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {'id': cursada_id})
    monkeypatch.setattr(db, 'obtener_estudiante_por_id', lambda estudiante_id: {
        'id': 4, 'nombre': 'Luz', 'apellido': 'Perez', 'padron': '111111',
    })
    monkeypatch.setattr(db, 'inscripcion_en_cursada', lambda estudiante_id, cursada_id: {'id': 1})
    monkeypatch.setattr(db, 'listar_evaluaciones', lambda cursada_id: [
        {'id': 1, 'nombre': 'Parcial', 'criterio': 'nota', 'modalidad': 'individual',
         'visibilidad': 'habilitado', 'requiere_corrector': True},
        {'id': 2, 'nombre': 'TP', 'criterio': 'entregado_no_entregado', 'modalidad': 'grupal',
         'visibilidad': 'habilitado', 'requiere_corrector': False},
        {'id': 3, 'nombre': 'Oculta', 'criterio': 'nota', 'modalidad': 'individual',
         'visibilidad': 'deshabilitado', 'requiere_corrector': True},
    ])
    monkeypatch.setattr(db, 'instancias_de_evaluaciones', lambda ids: [
        {'id': 10, 'evaluacion_id': 1, 'numero': 1, 'nombre': 'Instancia 1'},
        {'id': 20, 'evaluacion_id': 2, 'numero': 1, 'nombre': 'Instancia 1'},
    ])
    monkeypatch.setattr(db, 'grupos_de_estudiante', lambda estudiante_id: [
        {'grupo': {'id': 9, 'evaluacion_id': 2, 'nombre': 'Halcones'}},
    ])
    monkeypatch.setattr(db, 'notas_de_estudiante', lambda estudiante_id: [
        {'nota': 8, 'estado': None, 'instancia': {'id': 10}, 'corrector': {'id': 1, 'nombre': 'Ana', 'apellido': 'Gomez'}},
    ])
    monkeypatch.setattr(db, 'notas_grupo_de_grupos', lambda grupo_ids: [
        {'grupo_id': 9, 'nota': None, 'estado': 'entregado', 'instancia': {'id': 20}, 'corrector': None},
    ])

    resultado = calificaciones_de(3, 4)

    assert [categoria['nombre'] for categoria in resultado['categorias']] == ['Parcial', 'TP']
    assert resultado['categorias'][0]['instancias'][0]['nota'] == 8
    assert resultado['categorias'][0]['instancias'][0]['corrector']['apellido'] == 'Gomez'
    assert resultado['categorias'][1]['equipo']['nombre'] == 'Halcones'
    assert resultado['categorias'][1]['instancias'][0]['estado'] == 'entregado'
    assert resultado['categorias'][1]['requiere_corrector'] is False


def test_calificaciones_grupal_sin_equipo(monkeypatch):
    from gradebook_api.services.notas import calificaciones_de

    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {'id': cursada_id})
    monkeypatch.setattr(db, 'obtener_estudiante_por_id', lambda estudiante_id: {
        'id': 4, 'nombre': 'Luz', 'apellido': 'Perez', 'padron': '111111',
    })
    monkeypatch.setattr(db, 'inscripcion_en_cursada', lambda estudiante_id, cursada_id: {'id': 1})
    monkeypatch.setattr(db, 'listar_evaluaciones', lambda cursada_id: [
        {'id': 2, 'nombre': 'TP', 'criterio': 'nota', 'modalidad': 'grupal',
         'visibilidad': 'habilitado', 'requiere_corrector': True},
    ])
    monkeypatch.setattr(db, 'instancias_de_evaluaciones', lambda ids: [
        {'id': 20, 'evaluacion_id': 2, 'numero': 1, 'nombre': 'Instancia 1'},
    ])
    monkeypatch.setattr(db, 'grupos_de_estudiante', lambda estudiante_id: [])
    monkeypatch.setattr(db, 'notas_de_estudiante', lambda estudiante_id: [])
    monkeypatch.setattr(db, 'notas_grupo_de_grupos', lambda grupo_ids: [])

    instancia = calificaciones_de(3, 4)['categorias'][0]['instancias'][0]

    assert instancia['nota'] is None and instancia['estado'] is None


def test_calificaciones_grupal_muestra_nota_individual(monkeypatch):
    """En una grupal, la nota por estudiante (ajuste individual) pisa a la del equipo."""
    from gradebook_api.services.notas import calificaciones_de

    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {'id': cursada_id})
    monkeypatch.setattr(db, 'obtener_estudiante_por_id', lambda estudiante_id: {
        'id': 4, 'nombre': 'Luz', 'apellido': 'Perez', 'padron': '111111',
    })
    monkeypatch.setattr(db, 'inscripcion_en_cursada', lambda estudiante_id, cursada_id: {'id': 1})
    monkeypatch.setattr(db, 'listar_evaluaciones', lambda cursada_id: [
        {'id': 2, 'nombre': 'TP', 'criterio': 'nota', 'modalidad': 'grupal',
         'visibilidad': 'habilitado', 'requiere_corrector': True},
    ])
    monkeypatch.setattr(db, 'instancias_de_evaluaciones', lambda ids: [
        {'id': 20, 'evaluacion_id': 2, 'numero': 1, 'nombre': 'Individual'},
        {'id': 21, 'evaluacion_id': 2, 'numero': 2, 'nombre': 'Grupal'},
    ])
    monkeypatch.setattr(db, 'grupos_de_estudiante', lambda estudiante_id: [
        {'grupo': {'id': 9, 'evaluacion_id': 2, 'nombre': 'Halcones'}},
    ])
    monkeypatch.setattr(db, 'notas_de_estudiante', lambda estudiante_id: [
        {'nota': 6, 'estado': None, 'instancia': {'id': 20}, 'corrector': None},
        {'nota': 2, 'estado': None, 'instancia': {'id': 21}, 'corrector': None},
    ])
    monkeypatch.setattr(db, 'notas_grupo_de_grupos', lambda grupo_ids: [
        {'grupo_id': 9, 'nota': 10, 'estado': None, 'instancia': {'id': 21}, 'corrector': None},
    ])

    instancias = calificaciones_de(3, 4)['categorias'][0]['instancias']

    assert instancias[0]['nota'] == 6   # individual
    assert instancias[1]['nota'] == 2   # la individual pisa a la del equipo (10)


def test_mis_calificaciones_elige_la_cursada_vigente(monkeypatch):
    from gradebook_api.services import notas as service

    from datetime import date, timedelta

    hoy = date.today()
    monkeypatch.setattr(db, 'inscripciones_cursando_de', lambda estudiante_id: [
        {'cursada_id': 1}, {'cursada_id': 6},
    ])
    cursadas = {
        1: {'id': 1, 'anio': hoy.year, 'cuatrimestre': 2,
            'fecha_inicio': (hoy - timedelta(days=30)).isoformat(),
            'fecha_fin': (hoy + timedelta(days=30)).isoformat()},
        6: {'id': 6, 'anio': hoy.year + 1, 'cuatrimestre': 2,
            'fecha_inicio': (hoy + timedelta(days=200)).isoformat(),
            'fecha_fin': (hoy + timedelta(days=300)).isoformat()},
    }
    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: cursadas[cursada_id])
    capturado = {}
    monkeypatch.setattr(
        service, 'calificaciones_de',
        lambda cursada_id, estudiante_id: capturado.update(cursada=cursada_id, alumno=estudiante_id) or {'ok': True},
    )

    assert service.mis_calificaciones(4) == {'ok': True}
    assert capturado == {'cursada': 1, 'alumno': 4}


def test_mis_calificaciones_sin_cursada_404(monkeypatch):
    from gradebook_api.services.notas import mis_calificaciones

    monkeypatch.setattr(db, 'inscripciones_cursando_de', lambda estudiante_id: [])

    with pytest.raises(ValueError) as error:
        mis_calificaciones(4)

    assert error.value.args[1] == 404


# ---------------------------------------------------------------
# GET /me/calificaciones y /cursadas/{id}/estudiantes/{id}/calificaciones

def _mock_perfil(monkeypatch):
    """La cadena db completa que usa calificaciones_de con una categoría."""
    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {
        'id': cursada_id, 'anio': 2026, 'cuatrimestre': 2,
        'fecha_inicio': '2026-01-01', 'fecha_fin': '2026-12-31',
    })
    monkeypatch.setattr(db, 'obtener_estudiante_por_id', lambda estudiante_id: {
        'id': 4, 'nombre': 'Luz', 'apellido': 'Perez', 'padron': '111111',
    })
    monkeypatch.setattr(db, 'inscripcion_en_cursada',
                        lambda estudiante_id, cursada_id: {'id': 1})
    monkeypatch.setattr(db, 'inscripciones_cursando_de',
                        lambda estudiante_id: [{'cursada_id': 3}])
    monkeypatch.setattr(db, 'listar_evaluaciones', lambda cursada_id: [
        {'id': 1, 'nombre': 'Parcial', 'criterio': 'nota', 'modalidad': 'individual',
         'visibilidad': 'habilitado', 'requiere_corrector': True},
    ])
    monkeypatch.setattr(db, 'instancias_de_evaluaciones', lambda ids: [
        {'id': 10, 'evaluacion_id': 1, 'numero': 1, 'nombre': 'Instancia 1'},
    ])
    monkeypatch.setattr(db, 'grupos_de_estudiante', lambda estudiante_id: [])
    monkeypatch.setattr(db, 'notas_de_estudiante', lambda estudiante_id: [
        {'nota': 8, 'estado': None, 'instancia': {'id': 10}, 'corrector': None},
    ])
    monkeypatch.setattr(db, 'notas_grupo_de_grupos', lambda grupo_ids: [])


def test_get_me_calificaciones_200(client, monkeypatch):
    _mock_perfil(monkeypatch)

    respuesta = client.get('/gradebook_api/me/calificaciones', headers=_auth())

    assert respuesta.status_code == 200
    datos = respuesta.get_json()
    assert datos['estudiante']['padron'] == '111111'
    assert datos['categorias'][0]['nombre'] == 'Parcial'
    assert datos['categorias'][0]['instancias'][0]['nota'] == 8


def test_get_me_calificaciones_docente_403(client):
    respuesta = client.get('/gradebook_api/me/calificaciones',
                           headers=_auth(tipo='docente'))

    assert respuesta.status_code == 403


def test_get_me_calificaciones_sin_cursada_404(client, monkeypatch):
    monkeypatch.setattr(db, 'inscripciones_cursando_de', lambda estudiante_id: [])

    respuesta = client.get('/gradebook_api/me/calificaciones', headers=_auth())

    assert respuesta.status_code == 404


def test_get_calificaciones_docente_200(client, permitir_todo, monkeypatch):
    _mock_perfil(monkeypatch)

    respuesta = client.get('/gradebook_api/cursadas/3/estudiantes/4/calificaciones',
                           headers=_auth(tipo='docente'))

    assert respuesta.status_code == 200
    assert respuesta.get_json()['categorias'][0]['nombre'] == 'Parcial'


def test_get_calificaciones_sin_permiso_403(client, monkeypatch):
    monkeypatch.setattr(auth_service, 'tiene_permiso', lambda payload, codigo: False)

    respuesta = client.get('/gradebook_api/cursadas/3/estudiantes/4/calificaciones',
                           headers=_auth(tipo='docente'))

    assert respuesta.status_code == 403


def test_vista_muestra_nota_individual_y_de_equipo(monkeypatch):
    from gradebook_api.services.notas import vista_de_cursada

    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {'id': 1, 'anio': 2026, 'cuatrimestre': 2})
    monkeypatch.setattr(db, 'listar_evaluaciones', lambda cursada_id: [
        {'id': 1, 'nombre': 'Parcial', 'criterio': 'nota', 'modalidad': 'individual', 'visibilidad': 'habilitado'},
        {'id': 2, 'nombre': 'TP', 'criterio': 'nota', 'modalidad': 'grupal', 'visibilidad': 'habilitado'},
        {'id': 3, 'nombre': 'Oculta', 'criterio': 'nota', 'modalidad': 'individual', 'visibilidad': 'deshabilitado'},
    ])
    monkeypatch.setattr(db, 'instancias_de_evaluaciones', lambda ids: [
        {'id': 10, 'evaluacion_id': 1, 'numero': 1, 'nombre': '1.er parcial'},
        {'id': 20, 'evaluacion_id': 2, 'numero': 1, 'nombre': 'Entrega'},
    ])
    monkeypatch.setattr(db, 'notas_de_instancias', lambda ids: [
        {'instancia_id': 10, 'estudiante_id': 4, 'nota': 8, 'estado': None, 'corrector': {'apellido': 'Ejemplo'}},
    ])
    monkeypatch.setattr(db, 'notas_grupo_de_instancias', lambda ids: [
        {'instancia_id': 20, 'grupo_id': 9, 'nota': 7, 'estado': None, 'corrector': {'apellido': 'Gomez'}},
    ])
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [{'id': 9, 'evaluacion_id': 2}])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [{'grupo_id': 9, 'estudiante_id': 4}])
    monkeypatch.setattr(db, 'buscar_inscripciones_de_cursada', lambda anio, cuatrimestre, q=None, cursada_id=None: [
        {'estado': 'cursando', 'estudiantes': {'id': 4, 'apellido': 'Perez', 'nombre': 'Luz', 'padron': '111111', 'email': 'l@x'}},
        {'estado': 'baja', 'estudiantes': {'id': 3, 'apellido': 'Sosa', 'nombre': 'Nico', 'padron': '222222', 'email': 'n@x'}},
    ])

    resultado = vista_de_cursada(1)
    luz, nico = resultado['alumnos']

    assert [categoria['nombre'] for categoria in resultado['categorias']] == ['Parcial', 'TP']
    assert luz['apellido'] == 'Perez' and luz['notas']['10']['nota'] == 8
    assert luz['notas']['10']['corrector'] == 'Ejemplo'
    assert luz['notas']['20']['nota'] == 7 and luz['notas']['20']['corrector'] == 'Gomez'
    assert nico['estado'] == 'baja' and nico['notas']['20']['nota'] is None


def test_vista_filtra_por_cursada_id(monkeypatch):
    """La planilla es de la cursada exacta: anio+cuatri podrían mezclar
    inscriptos de otra materia del mismo período."""
    capturado = {}
    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {
        'id': 7, 'anio': 2026, 'cuatrimestre': 2,
    })
    monkeypatch.setattr(db, 'listar_evaluaciones', lambda cursada_id: [])
    monkeypatch.setattr(db, 'instancias_de_evaluaciones', lambda ids: [])
    monkeypatch.setattr(db, 'notas_de_instancias', lambda ids: [])
    monkeypatch.setattr(db, 'notas_grupo_de_instancias', lambda ids: [])
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [])

    def _buscar(anio, cuatrimestre, q=None, cursada_id=None):
        capturado['anio'], capturado['cuatrimestre'], capturado['cursada_id'] = anio, cuatrimestre, cursada_id
        return []

    monkeypatch.setattr(db, 'buscar_inscripciones_de_cursada', _buscar)

    from gradebook_api.services.notas import vista_de_cursada
    vista_de_cursada(7)

    assert capturado == {'anio': 2026, 'cuatrimestre': 2, 'cursada_id': 7}


def test_get_vista_200(client, permitir_todo, monkeypatch):
    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {
        'id': 1, 'anio': 2026, 'cuatrimestre': 2,
    })
    monkeypatch.setattr(db, 'listar_evaluaciones', lambda cursada_id: [])
    monkeypatch.setattr(db, 'instancias_de_evaluaciones', lambda ids: [])
    monkeypatch.setattr(db, 'notas_de_instancias', lambda ids: [])
    monkeypatch.setattr(db, 'notas_grupo_de_instancias', lambda ids: [])
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [])
    monkeypatch.setattr(db, 'buscar_inscripciones_de_cursada',
                        lambda *args, **kwargs: [
                            {'estado': 'cursando',
                             'estudiantes': {'id': 4, 'apellido': 'Perez', 'nombre': 'Luz',
                                             'padron': '111111', 'email': 'l@x'}},
                        ])

    respuesta = client.get('/gradebook_api/cursadas/1/vista',
                           headers=_auth(tipo='docente'))

    assert respuesta.status_code == 200
    assert respuesta.get_json()['alumnos'][0]['apellido'] == 'Perez'


def test_get_vista_sin_permiso_403(client, monkeypatch):
    """La planilla es del docente: un alumno (o quien no tenga notas.leer)
    no puede ver las notas de todos."""
    monkeypatch.setattr(auth_service, 'tiene_permiso', lambda payload, codigo: False)

    respuesta = client.get('/gradebook_api/cursadas/1/vista', headers=_auth())

    assert respuesta.status_code == 403


def test_get_vista_cursada_inexistente_404(client, permitir_todo, monkeypatch):
    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: None)

    respuesta = client.get('/gradebook_api/cursadas/99/vista',
                           headers=_auth(tipo='docente'))

    assert respuesta.status_code == 404
