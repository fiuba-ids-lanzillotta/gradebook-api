import pytest
from postgrest.exceptions import APIError

import app as app_module
from gradebook_api import db, cache
from gradebook_api.services import grupos
from gradebook_api.services import auth as auth_service
from gradebook_api.utils import construir_error_api, generar_token


@pytest.fixture
def client():
    app_module.app.config['TESTING'] = True
    return app_module.app.test_client()


@pytest.fixture(autouse=True)
def _cache_desactivado(monkeypatch):
    """Neutraliza el cache (evita depender de Redis)."""
    monkeypatch.setattr(cache, 'obtener', lambda clave: None)
    monkeypatch.setattr(cache, 'guardar', lambda clave, valor, ttl: None)
    monkeypatch.setattr(cache, 'invalidar', lambda *claves: None)


@pytest.fixture
def permitir_todo(monkeypatch):
    """Hace que el chequeo de permisos pase siempre."""
    monkeypatch.setattr(auth_service, 'tiene_permiso', lambda payload, codigo: True)


def _auth(tipo='docente', rol='super_admin'):
    return {'Authorization': f'Bearer {generar_token(1, tipo, rol, "p@fi.uba.ar")}'}


def test_listar_de_cursada_cuenta_integrantes(monkeypatch):
    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {'id': cursada_id})
    monkeypatch.setattr(db, 'listar_evaluaciones_grupales', lambda cursada_id: [{'id': 8, 'nombre': 'TP'}])
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [{
        'id': 3, 'evaluacion_id': 8, 'numero': 1, 'nombre': 'Equipo1', 'owner_id': 2, 'tutor_id': None,
    }])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [
        {'grupo_id': 3, 'estudiante_id': 2, 'estudiantes': {'id': 2, 'nombre': 'Ana', 'apellido': 'Paz', 'padron': '1'}},
    ])
    monkeypatch.setattr(db, 'obtener_docente_por_id', lambda docente_id: {})

    resultado = grupos.listar_de_cursada(1)

    assert resultado['grupos'][0]['nombre'] == 'Equipo1'
    assert resultado['grupos'][0]['integrantes'] == 1
    assert resultado['grupos'][0]['evaluacion_nombre'] == 'TP'


def test_detalle_no_ofrece_el_mismo_equipo(monkeypatch):
    monkeypatch.setattr(db, 'obtener_grupo', lambda grupo_id: {
        'id': 3, 'owner_id': 2, 'evaluacion_id': 8, 'tutor_id': None, 'nombre': 'Alfa', 'numero': 1,
    })
    monkeypatch.setattr(db, 'obtener_evaluacion', lambda evaluacion_id: {'id': 8, 'cursada_id': 1, 'nombre': 'TP'})
    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {'id': 1, 'anio': 2026, 'cuatrimestre': 2})
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [
        {'id': 3, 'nombre': 'Alfa'},
        {'id': 4, 'nombre': 'Beta'},
    ])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [])
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [])
    monkeypatch.setattr(db, 'obtener_docente_por_id', lambda docente_id: {})

    resultado = grupos.detalle('3')

    assert [fila['nombre'] for fila in resultado['otros_grupos']] == ['Beta']


def test_echar_al_unico_owner_no_deja_el_equipo_vacio(monkeypatch):
    monkeypatch.setattr(db, 'obtener_grupo', lambda grupo_id: {
        'id': 3, 'owner_id': 2, 'evaluacion_id': 8, 'tutor_id': None, 'nombre': 'Equipo1', 'numero': 1,
    })
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [{'grupo_id': 3, 'estudiante_id': 2}])

    with pytest.raises(ValueError) as error:
        grupos.echar_integrante(3, 2)

    assert error.value.args[1] == 409


def test_agregar_integrante_ya_en_otro_equipo_409(monkeypatch):
    monkeypatch.setattr(db, 'obtener_grupo', lambda grupo_id: {
        'id': 3, 'evaluacion_id': 8, 'owner_id': 2, 'tutor_id': None, 'nombre': 'Alfa', 'numero': 1,
    })
    monkeypatch.setattr(db, 'obtener_evaluacion', lambda evaluacion_id: {'id': 8, 'cursada_id': 1})
    monkeypatch.setattr(db, 'obtener_inscripcion', lambda cursada_id, estudiante_id: {'estado': 'cursando'})
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [{'id': 3}, {'id': 4}])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [{'grupo_id': 4, 'estudiante_id': 7}])

    with pytest.raises(ValueError) as error:
        grupos.agregar_integrante(3, 7)

    assert error.value.args[1] == 409


def test_asignar_tutores_item_invalido_400():
    with pytest.raises(ValueError) as error:
        grupos.asignar_tutores(['no-es-un-dict'])

    assert error.value.args[1] == 400


def _preparar_tutores(monkeypatch, requiere_corrector=True):
    monkeypatch.setattr(db, 'obtener_grupo', lambda grupo_id: {
        'id': grupo_id, 'evaluacion_id': 8, 'numero': 1, 'nombre': 'Alfa', 'owner_id': 2, 'tutor_id': None,
    })
    monkeypatch.setattr(db, 'obtener_evaluacion', lambda evaluacion_id: {
        'id': 8, 'nombre': 'TP', 'requiere_corrector': requiere_corrector,
    })
    cargos = {5: 'Ayudante', 6: 'Colaborador', 7: 'Profesor', 8: 'Ayudante'}
    monkeypatch.setattr(db, 'obtener_docente_por_id',
                        lambda docente_id: {'id': docente_id, 'activo': True, 'rol': cargos.get(docente_id)})
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones',
                        lambda ids: [{'id': 3, 'tutor_id': None}, {'id': 4, 'tutor_id': 5}])
    actualizaciones = []
    monkeypatch.setattr(db, 'actualizar_grupo', lambda grupo_id, campos: actualizaciones.append(campos))
    monkeypatch.setattr('gradebook_api.registro.registrar', lambda *args, **kwargs: None)
    return actualizaciones


def test_asignar_tutores_rechaza_evaluacion_sin_corrector(monkeypatch):
    actualizaciones = _preparar_tutores(monkeypatch, requiere_corrector=False)

    with pytest.raises(ValueError) as error:
        grupos.asignar_tutores([{'grupo_id': 3, 'tutor_id': 5}])

    assert error.value.args[1] == 400
    assert actualizaciones == []


def test_asignar_tutores_permite_desasignar_sin_corrector(monkeypatch):
    actualizaciones = _preparar_tutores(monkeypatch, requiere_corrector=False)

    resultado = grupos.asignar_tutores([{'grupo_id': 3, 'tutor_id': None}])

    assert actualizaciones == [{'tutor_id': None}]
    assert resultado['sin_tutor'] == 1


def test_asignar_tutores_ok_con_corrector(monkeypatch):
    actualizaciones = _preparar_tutores(monkeypatch, requiere_corrector=True)

    resultado = grupos.asignar_tutores([{'grupo_id': 3, 'tutor_id': 5}])

    assert actualizaciones == [{'tutor_id': 5}]
    assert resultado['actualizados'] == 1


def test_asignar_tutores_rechaza_colaborador_como_tutor(monkeypatch):
    actualizaciones = _preparar_tutores(monkeypatch)

    with pytest.raises(ValueError) as error:
        grupos.asignar_tutores([{'grupo_id': 3, 'tutor_id': 6}])

    assert error.value.args[1] == 400
    assert actualizaciones == []


def test_asignar_tutores_cotutor_rechaza_profesor(monkeypatch):
    actualizaciones = _preparar_tutores(monkeypatch)

    resultado = grupos.asignar_tutores([{'grupo_id': 3, 'tutor_id': 7, 'cotutor_id': 6}])
    assert actualizaciones == [{'tutor_id': 7, 'cotutor_id': 6}]
    assert resultado['actualizados'] == 1

    actualizaciones.clear()
    with pytest.raises(ValueError) as error:
        grupos.asignar_tutores([{'grupo_id': 3, 'tutor_id': 5, 'cotutor_id': 7}])

    assert error.value.args[1] == 400
    assert actualizaciones == []


def test_asignar_tutores_cotutor_ayudante_ok_si_no_tutorea(monkeypatch):
    actualizaciones = _preparar_tutores(monkeypatch)

    grupos.asignar_tutores([{'grupo_id': 3, 'tutor_id': 7, 'cotutor_id': 8}])

    assert actualizaciones == [{'tutor_id': 7, 'cotutor_id': 8}]


def test_asignar_tutores_cotutor_rechaza_tutor_de_la_evaluacion(monkeypatch):
    actualizaciones = _preparar_tutores(monkeypatch)

    with pytest.raises(ValueError) as error:
        grupos.asignar_tutores([{'grupo_id': 3, 'tutor_id': 7, 'cotutor_id': 5}])

    assert error.value.args[1] == 400
    assert actualizaciones == []


def test_asignar_tutores_cotutor_distinto_del_tutor(monkeypatch):
    actualizaciones = _preparar_tutores(monkeypatch)

    with pytest.raises(ValueError) as error:
        grupos.asignar_tutores([{'grupo_id': 3, 'tutor_id': 8, 'cotutor_id': 8}])

    assert error.value.args[1] == 400
    assert actualizaciones == []


def test_asignar_tutores_sin_clave_cotutor_no_la_toca(monkeypatch):
    actualizaciones = _preparar_tutores(monkeypatch)

    grupos.asignar_tutores([{'grupo_id': 3, 'tutor_id': 5}])

    assert actualizaciones == [{'tutor_id': 5}]


def test_listar_incluye_requiere_corrector(monkeypatch):
    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {'id': cursada_id})
    monkeypatch.setattr(db, 'listar_evaluaciones_grupales', lambda cursada_id: [
        {'id': 8, 'nombre': 'TP', 'requiere_corrector': False},
    ])
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [{
        'id': 3, 'evaluacion_id': 8, 'numero': 1, 'nombre': 'Equipo1', 'owner_id': 2, 'tutor_id': None,
    }])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [])
    monkeypatch.setattr(db, 'obtener_docente_por_id', lambda docente_id: {})

    resultado = grupos.listar_de_cursada(1)

    assert resultado['grupos'][0]['requiere_corrector'] is False


def _equipos_para_transferir(monkeypatch, miembros_origen):
    """Origen id=3 y destino id=4 en la misma evaluación; devuelve las llamadas."""
    grupos_db = {
        3: {'id': 3, 'evaluacion_id': 8, 'numero': 1, 'nombre': 'Alfa', 'owner_id': 7, 'tutor_id': None},
        4: {'id': 4, 'evaluacion_id': 8, 'numero': 2, 'nombre': 'Beta', 'owner_id': 9, 'tutor_id': None},
    }
    miembros = {
        3: [{'grupo_id': 3, 'estudiante_id': miembro, 'estudiantes': {'id': miembro}}
            for miembro in miembros_origen],
        4: [{'grupo_id': 4, 'estudiante_id': 9, 'estudiantes': {'id': 9}}],
    }
    llamadas = {'borrados': [], 'altas': [], 'quitados': [], 'coronas': []}
    monkeypatch.setattr(db, 'obtener_grupo', lambda grupo_id: grupos_db[grupo_id])
    monkeypatch.setattr(db, 'miembros_de_grupos',
                        lambda ids: [fila for grupo_id in ids for fila in miembros.get(grupo_id, [])])
    monkeypatch.setattr(db, 'obtener_evaluacion', lambda evaluacion_id: {'id': 8, 'cursada_id': 1})
    monkeypatch.setattr(db, 'obtener_cursada_por_id', lambda cursada_id: {'id': cursada_id})
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones',
                        lambda ids: [fila for fila in grupos_db.values()])
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [])
    monkeypatch.setattr(db, 'obtener_estudiante_por_id',
                        lambda est_id: {'id': est_id, 'nombre': 'N', 'apellido': 'A'})
    monkeypatch.setattr(db, 'eliminar_grupo', lambda grupo_id: llamadas['borrados'].append(grupo_id))
    monkeypatch.setattr(db, 'agregar_miembro',
                        lambda grupo_id, est_id: llamadas['altas'].append((grupo_id, est_id)))
    monkeypatch.setattr(db, 'quitar_miembro',
                        lambda grupo_id, est_id: llamadas['quitados'].append((grupo_id, est_id)))
    monkeypatch.setattr(db, 'actualizar_grupo',
                        lambda grupo_id, datos: llamadas['coronas'].append(datos))
    monkeypatch.setattr('gradebook_api.registro.registrar', lambda *args, **kwargs: None)
    return llamadas


def test_transferir_al_ultimo_integrante_borra_el_equipo_origen(monkeypatch):
    llamadas = _equipos_para_transferir(monkeypatch, miembros_origen=[7])

    resultado = grupos.transferir_integrante(3, 7, 4)

    assert llamadas['borrados'] == [3]
    assert llamadas['altas'] == [(4, 7)]
    assert llamadas['quitados'] == []
    assert resultado['origen_eliminado'] is True
    assert resultado['id'] == 4


def test_transferir_sin_vaciar_no_borra_el_equipo(monkeypatch):
    llamadas = _equipos_para_transferir(monkeypatch, miembros_origen=[7, 5])

    resultado = grupos.transferir_integrante(3, 5, 4)

    assert llamadas['borrados'] == []
    assert llamadas['quitados'] == [(3, 5)]
    assert llamadas['altas'] == [(4, 5)]
    assert 'origen_eliminado' not in resultado


# --- rutas ---

def test_get_grupos_de_cursada_ok(client, permitir_todo, monkeypatch):
    monkeypatch.setattr('gradebook_api.routes.grupos.listar_de_cursada',
                        lambda cursada_id: {'grupos': [{'id': 3, 'nombre': 'Alfa'}]})

    respuesta = client.get('/gradebook_api/cursadas/9/grupos', headers=_auth())

    assert respuesta.status_code == 200
    assert respuesta.get_json()['grupos'][0]['nombre'] == 'Alfa'


def test_get_grupo_no_existe_404(client, permitir_todo, monkeypatch):
    def _detalle(grupo_id):
        raise ValueError(construir_error_api(
            code='grupo.not.found', message='Equipo no encontrado', description='x',
        ), 404)

    monkeypatch.setattr('gradebook_api.routes.grupos.detalle', _detalle)

    respuesta = client.get('/gradebook_api/grupos/99', headers=_auth())

    assert respuesta.status_code == 404
    assert respuesta.get_json()['errors'][0]['code'] == 'grupo.not.found'


def test_put_grupo_sin_permiso_403(client, monkeypatch):
    monkeypatch.setattr(auth_service, 'tiene_permiso', lambda payload, codigo: False)

    respuesta = client.put('/gradebook_api/grupos/3', headers=_auth(), json={'nombre': 'X'})

    assert respuesta.status_code == 403
    assert respuesta.get_json()['errors'][0]['code'] == 'auth.forbidden'


def test_put_tutores_ok(client, permitir_todo, monkeypatch):
    monkeypatch.setattr('gradebook_api.routes.grupos.asignar_tutores',
                        lambda asignaciones: {'actualizados': len(asignaciones), 'sin_tutor': 0})

    respuesta = client.put('/gradebook_api/grupos/tutores', headers=_auth(),
                           json={'asignaciones': [{'grupo_id': 3, 'tutor_id': 2}]})

    assert respuesta.status_code == 200
    assert respuesta.get_json()['actualizados'] == 1


def test_post_integrante_201(client, permitir_todo, monkeypatch):
    monkeypatch.setattr('gradebook_api.routes.grupos.agregar_integrante',
                        lambda grupo_id, estudiante_id: {'id': grupo_id})

    respuesta = client.post('/gradebook_api/grupos/3/integrantes',
                            headers=_auth(), json={'estudiante_id': 7})

    assert respuesta.status_code == 201


def test_delete_integrante_ok(client, permitir_todo, monkeypatch):
    monkeypatch.setattr('gradebook_api.routes.grupos.echar_integrante',
                        lambda grupo_id, estudiante_id: {'id': grupo_id})

    respuesta = client.delete('/gradebook_api/grupos/3/integrantes/7', headers=_auth())

    assert respuesta.status_code == 200


def test_post_transferir_ok(client, permitir_todo, monkeypatch):
    capturado = {}

    def _transferir(grupo_id, estudiante_id, destino):
        capturado['destino'] = destino
        return {'id': grupo_id}

    monkeypatch.setattr('gradebook_api.routes.grupos.transferir_integrante', _transferir)

    respuesta = client.post('/gradebook_api/grupos/3/integrantes/7/transferir',
                            headers=_auth(), json={'grupo_destino_id': 4})

    assert respuesta.status_code == 200
    assert capturado['destino'] == 4


def _alumno_sin_equipo(monkeypatch, abierta=True):
    monkeypatch.setattr(db, 'obtener_estudiante_por_id', lambda estudiante_id: {
        'id': estudiante_id, 'padron': '10', 'nombre': 'Ana', 'apellido': 'Paz',
    })
    monkeypatch.setattr(db, 'inscripciones_cursando_de', lambda estudiante_id: [{'cursada_id': 1}])
    monkeypatch.setattr(db, 'listar_evaluaciones_grupales', lambda cursada_id: [{
        'id': 8, 'cursada_id': 1, 'nombre': 'TP grupal', 'permite_crear_grupos': abierta,
    }])
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [])


def test_mi_equipo_puede_crear_cuando_la_evaluacion_esta_abierta(monkeypatch):
    _alumno_sin_equipo(monkeypatch)

    resultado = grupos.mi_equipo(2)

    assert resultado['puede_crear'] is True
    assert resultado['grupo'] is None
    assert resultado['evaluacion']['nombre'] == 'TP grupal'


def test_crear_mi_equipo_falla_si_la_creacion_esta_cerrada(monkeypatch):
    _alumno_sin_equipo(monkeypatch, abierta=False)

    with pytest.raises(ValueError) as error:
        grupos.crear_mi_equipo(2, 'Halcones', [])

    assert error.value.args[1] == 409


def test_crear_mi_equipo_reintenta_si_el_numero_se_ocupo(monkeypatch):
    _alumno_sin_equipo(monkeypatch)
    numeros = iter([5, 6])
    llamadas = {'insertos': 0}
    monkeypatch.setattr(db, 'proximo_numero_grupo', lambda cursada_id: next(numeros))

    def _insertar(evaluacion_id, numero, nombre, owner_id, tutor_id=None, cotutor_id=None):
        llamadas['insertos'] += 1
        if numero == 5:
            raise APIError({'code': '23505', 'message': 'dup', 'details': '', 'hint': ''})
        return {'id': 30, 'numero': numero, 'nombre': nombre, 'evaluacion_id': evaluacion_id}

    monkeypatch.setattr(db, 'insertar_grupo', _insertar)
    monkeypatch.setattr(db, 'agregar_miembro', lambda grupo_id, estudiante_id: None)
    monkeypatch.setattr('gradebook_api.registro.registrar', lambda *args, **kwargs: None)

    grupos.crear_mi_equipo(2, 'Halcones', [])

    assert llamadas['insertos'] == 2


def test_salir_del_owner_solo_no_puede(monkeypatch):
    _equipo_de(monkeypatch, owner_id=2, miembros=[2])

    with pytest.raises(ValueError) as error:
        grupos.salir_de_mi_equipo(2)

    assert error.value.args[1] == 409


def test_salir_del_owner_asigna_la_corona_al_azar(monkeypatch):
    cambios = {}
    _equipo_de(monkeypatch, owner_id=2, miembros=[2, 5, 9])
    monkeypatch.setattr(grupos.random, 'choice', lambda opciones: 9)
    monkeypatch.setattr(db, 'actualizar_grupo', lambda grupo_id, datos: cambios.update(datos))
    monkeypatch.setattr(db, 'quitar_miembro', lambda grupo_id, estudiante_id: cambios.update({'salio': estudiante_id}))
    monkeypatch.setattr('gradebook_api.registro.registrar', lambda *args, **kwargs: None)

    grupos.salir_de_mi_equipo(2)

    assert cambios['owner_id'] == 9
    assert cambios['salio'] == 2


def _equipo_de(monkeypatch, owner_id, miembros):
    filas = [
        {'grupo_id': 3, 'estudiante_id': miembro, 'estudiantes': {
            'id': miembro, 'nombre': 'N', 'apellido': 'A', 'padron': str(miembro),
        }}
        for miembro in miembros
    ]
    monkeypatch.setattr(db, 'obtener_estudiante_por_id', lambda estudiante_id: {
        'id': estudiante_id, 'padron': '10', 'nombre': 'Ana', 'apellido': 'Paz',
    })
    monkeypatch.setattr(db, 'inscripciones_cursando_de', lambda estudiante_id: [{'cursada_id': 1}])
    monkeypatch.setattr(db, 'listar_evaluaciones_grupales', lambda cursada_id: [{
        'id': 8, 'cursada_id': 1, 'nombre': 'TP', 'permite_crear_grupos': True,
    }])
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [{
        'id': 3, 'evaluacion_id': 8, 'numero': 1, 'nombre': 'Halcones', 'owner_id': owner_id, 'tutor_id': None,
    }])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: filas)


def test_salir_de_un_integrante_no_cambia_la_corona(monkeypatch):
    cambios = {}
    _equipo_de(monkeypatch, owner_id=2, miembros=[2, 5])
    monkeypatch.setattr(db, 'actualizar_grupo', lambda grupo_id, datos: cambios.update({'owner': datos}))
    monkeypatch.setattr(db, 'quitar_miembro', lambda grupo_id, estudiante_id: cambios.update({'salio': estudiante_id}))
    monkeypatch.setattr('gradebook_api.registro.registrar', lambda *args, **kwargs: None)

    grupos.salir_de_mi_equipo(5)

    assert cambios['salio'] == 5
    assert 'owner' not in cambios


def test_mi_equipo_lista_candidatos_que_no_estan_en_un_equipo(monkeypatch):
    _equipo_de(monkeypatch, owner_id=2, miembros=[2])
    monkeypatch.setattr(db, 'inscriptos_cursando', lambda cursada_id: [
        {'estudiantes': {'id': 2, 'padron': '2', 'nombre': 'Ana', 'apellido': 'Paz'}},
        {'estudiantes': {'id': 7, 'padron': '7', 'nombre': 'Leo', 'apellido': 'Sosa'}},
    ])

    resultado = grupos.mi_equipo(2, con_candidatos=True)

    assert [fila['id'] for fila in resultado['grupo']['candidatos']] == [7]


def test_agregar_por_padron_no_encuentra_al_alumno(monkeypatch):
    monkeypatch.setattr(db, 'obtener_estudiante_por_id', lambda estudiante_id: {
        'id': estudiante_id, 'padron': '10', 'nombre': 'Ana', 'apellido': 'Paz',
    })
    monkeypatch.setattr(db, 'inscripciones_cursando_de', lambda estudiante_id: [{'cursada_id': 1}])
    monkeypatch.setattr(db, 'listar_evaluaciones_grupales', lambda cursada_id: [{
        'id': 8, 'cursada_id': 1, 'nombre': 'TP', 'permite_crear_grupos': True,
    }])
    monkeypatch.setattr(db, 'listar_grupos_de_evaluaciones', lambda ids: [{
        'id': 3, 'evaluacion_id': 8, 'numero': 1, 'nombre': 'Halcones', 'owner_id': 2, 'tutor_id': None,
    }])
    monkeypatch.setattr(db, 'miembros_de_grupos', lambda ids: [
        {'grupo_id': 3, 'estudiante_id': 2, 'estudiantes': {'id': 2, 'nombre': 'Ana', 'apellido': 'Paz', 'padron': '10'}},
    ])
    monkeypatch.setattr(db, 'obtener_estudiante_por_padron', lambda padron: {})

    with pytest.raises(ValueError) as error:
        grupos.agregar_por_padron(2, '999')

    assert error.value.args[1] == 404
