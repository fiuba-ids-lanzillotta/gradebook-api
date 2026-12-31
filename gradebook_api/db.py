import logging
import time
from datetime import datetime, timezone

from supabase import create_client, Client

from .config import (
    SUPABASE_URL,
    SUPABASE_KEY,
    ASISTENCIA_DB_MAX_REINTENTOS,
    ASISTENCIA_DB_BACKOFF_MS,
)

logger = logging.getLogger(__name__)


def _crear_cliente_supabase() -> Client:
    """Crea un cliente de Supabase (PostgREST)."""
    return create_client(SUPABASE_URL, SUPABASE_KEY)


# Cliente de Supabase compartido por toda la aplicación (habla PostgREST).
cliente: Client = _crear_cliente_supabase()


def _ahora_iso() -> str:
    """Timestamp actual en ISO-8601 (UTC). La API mantiene `created_at`/`updated_at` (no hay trigger)."""
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------
# Roles y permisos (RBAC)
# ---------------------------------------------------------------

CAMPOS_ROL     = 'id, codigo, nombre, descripcion'
CAMPOS_PERMISO = 'id, codigo, descripcion'


def obtener_todos_los_roles() -> list[dict]:
    """Retorna el catálogo de roles ordenado por id."""
    return cliente.table('roles').select(CAMPOS_ROL).order('id').execute().data


def obtener_rol_por_codigo(codigo: str) -> dict:
    """Retorna el rol con el código dado, o un dict vacío si no existe."""
    filas = cliente.table('roles').select(CAMPOS_ROL).eq('codigo', codigo).execute().data

    return filas[0] if filas else {}


def obtener_todos_los_permisos() -> list[dict]:
    """Retorna el catálogo de permisos ordenado por código."""
    return cliente.table('permisos').select(CAMPOS_PERMISO).order('codigo').execute().data


def obtener_permisos_por_codigos(codigos: list[str]) -> list[dict]:
    """Retorna los permisos cuyos códigos están en la lista dada."""
    if not codigos:
        return []

    return cliente.table('permisos').select(CAMPOS_PERMISO).in_('codigo', codigos).execute().data


def obtener_codigos_permisos_de_rol(rol_id: int) -> list[str]:
    """Retorna los códigos de permiso asociados a un rol (matriz roles_permisos)."""
    filas = cliente.table('roles_permisos').select('permisos(codigo)').eq('rol_id', rol_id).execute().data

    return [fila['permisos']['codigo'] for fila in filas if fila.get('permisos')]


def reemplazar_permisos_de_rol(rol_id: int, permiso_ids: list[int]) -> None:
    """Reemplaza el conjunto de permisos de un rol (borra e inserta)."""
    cliente.table('roles_permisos').delete().eq('rol_id', rol_id).execute()

    if permiso_ids:
        cliente.table('roles_permisos').insert(
            [{'rol_id': rol_id, 'permiso_id': permiso_id} for permiso_id in permiso_ids]
        ).execute()


# ---------------------------------------------------------------
# Docentes
# ---------------------------------------------------------------

CAMPOS_DOCENTE      = 'id, nombre, apellido, email, rol, foto, activo, created_at, updated_at'
CAMPOS_DOCENTE_AUTH = CAMPOS_DOCENTE + ', password_hash'


def obtener_todos_los_docentes() -> list[dict]:
    """Retorna todos los docentes ordenados por apellido."""
    return cliente.table('docentes').select(CAMPOS_DOCENTE).order('apellido').execute().data


def obtener_docente_por_id(docente_id: int) -> dict:
    """Retorna el docente con el id dado, o un dict vacío si no existe."""
    filas = cliente.table('docentes').select(CAMPOS_DOCENTE).eq('id', docente_id).execute().data

    return filas[0] if filas else {}


def obtener_docente_por_email(email: str) -> dict:
    """Retorna el docente con el email dado (incluye password_hash, para login)."""
    filas = cliente.table('docentes').select(CAMPOS_DOCENTE_AUTH).eq('email', email).execute().data

    return filas[0] if filas else {}


def cargos_de_docentes(docente_ids: list[int]) -> dict[int, str]:
    """Cargo de cátedra (Profesor, Ayudante, Colaborador) por id de docente."""
    if not docente_ids:
        return {}

    filas = (cliente.table('docentes')
             .select('id, rol')
             .in_('id', list(set(docente_ids)))
             .execute().data)

    return {fila['id']: fila.get('rol') or '' for fila in filas}


def insertar_docente(nombre: str, apellido: str, email: str, rol: str,
                     foto: str, password_hash: str) -> int:
    """Inserta un nuevo docente y retorna el id generado. `updated_at` queda null (solo se creó)."""
    filas = cliente.table('docentes').insert({
        'nombre':        nombre,
        'apellido':      apellido,
        'email':         email,
        'rol':           rol,
        'foto':          foto,
        'password_hash': password_hash,
        'created_at':    _ahora_iso(),
    }).execute().data

    return filas[0]['id']


def actualizar_docente(docente_id: int, nombre: str, apellido: str,
                       email: str, rol: str, foto: str) -> int:
    """Actualiza los datos de perfil de un docente (no el password)."""
    filas = cliente.table('docentes').update({
        'nombre':     nombre,
        'apellido':   apellido,
        'email':      email,
        'rol':        rol,
        'foto':       foto,
        'updated_at': _ahora_iso(),
    }).eq('id', docente_id).execute().data

    return len(filas)


def actualizar_password_docente(docente_id: int, password_hash: str) -> int:
    """Actualiza el password_hash de un docente."""
    filas = cliente.table('docentes').update(
        {'password_hash': password_hash, 'updated_at': _ahora_iso()}
    ).eq('id', docente_id).execute().data

    return len(filas)


def desactivar_docente(docente_id: int) -> int:
    """
    Borrado lógico de un docente (setea activo=False).
    Retorna la cantidad de filas afectadas.
    """
    filas = cliente.table('docentes').update(
        {'activo': False, 'updated_at': _ahora_iso()}
    ).eq('id', docente_id).execute().data

    return len(filas)


def obtener_overrides_docente(docente_id: int) -> list[dict]:
    """Retorna los overrides de permisos de un docente: [{codigo, concedido}]."""
    filas = (cliente.table('docentes_permisos')
             .select('concedido, permisos(codigo)')
             .eq('docente_id', docente_id)
             .execute().data)

    return [{'codigo': fila['permisos']['codigo'], 'concedido': fila['concedido']}
            for fila in filas if fila.get('permisos')]


def reemplazar_overrides_docente(docente_id: int, overrides: list[dict]) -> None:
    """Reemplaza los overrides de un docente. `overrides`: [{permiso_id, concedido}]."""
    cliente.table('docentes_permisos').delete().eq('docente_id', docente_id).execute()

    if overrides:
        cliente.table('docentes_permisos').insert(
            [{'docente_id': docente_id, **override} for override in overrides]
        ).execute()


# ---------------------------------------------------------------
# Estudiantes
# ---------------------------------------------------------------

CAMPOS_ESTUDIANTE      = 'id, padron, nombre, apellido, email, activo, created_at, updated_at'
CAMPOS_ESTUDIANTE_AUTH = CAMPOS_ESTUDIANTE + ', password_hash'


def obtener_todos_los_estudiantes() -> list[dict]:
    """Retorna todos los estudiantes ordenados por apellido."""
    return cliente.table('estudiantes').select(CAMPOS_ESTUDIANTE).order('apellido').execute().data


def obtener_estudiante_por_id(estudiante_id: int) -> dict:
    """Retorna el estudiante con el id dado, o un dict vacío si no existe."""
    filas = cliente.table('estudiantes').select(CAMPOS_ESTUDIANTE).eq('id', estudiante_id).execute().data

    return filas[0] if filas else {}


def obtener_estudiante_por_email(email: str) -> dict:
    """Retorna el estudiante con el email dado (incluye password_hash, para login)."""
    filas = cliente.table('estudiantes').select(CAMPOS_ESTUDIANTE_AUTH).eq('email', email).execute().data

    return filas[0] if filas else {}


def obtener_estudiante_por_padron(padron: str) -> dict:
    """Retorna el estudiante con el padrón dado, o un dict vacío si no existe."""
    filas = cliente.table('estudiantes').select(CAMPOS_ESTUDIANTE).eq('padron', padron).execute().data

    return filas[0] if filas else {}


def insertar_estudiante(padron: str, nombre: str, apellido: str,
                        email: str, password_hash: str) -> int:
    """Inserta un nuevo estudiante y retorna el id generado. `updated_at` queda null (solo se creó)."""
    filas = cliente.table('estudiantes').insert({
        'padron':        padron,
        'nombre':        nombre,
        'apellido':      apellido,
        'email':         email,
        'password_hash': password_hash,
        'created_at':    _ahora_iso(),
    }).execute().data

    return filas[0]['id']


def actualizar_estudiante(estudiante_id: int, padron: str, nombre: str,
                          apellido: str, email: str) -> int:
    """Actualiza los datos de perfil de un estudiante (no el password)."""
    filas = cliente.table('estudiantes').update({
        'padron':     padron,
        'nombre':     nombre,
        'apellido':   apellido,
        'email':      email,
        'updated_at': _ahora_iso(),
    }).eq('id', estudiante_id).execute().data

    return len(filas)


# ---------------------------------------------------------------
# Materias, cursadas e inscripciones
# ---------------------------------------------------------------

CAMPOS_MATERIA = 'id, codigo, nombre, descripcion'
CAMPOS_CURSADA = 'id, materia_id, anio, cuatrimestre, fecha_inicio, fecha_fin'


def obtener_materia_por_codigo(codigo: str) -> dict:
    """Retorna la materia con el código dado, o un dict vacío si no existe."""
    filas = cliente.table('materias').select(CAMPOS_MATERIA).eq('codigo', codigo).execute().data

    return filas[0] if filas else {}


def obtener_cursada_por_id(cursada_id: int) -> dict:
    """Retorna la cursada con el id dado, o un dict vacío si no existe."""
    filas = cliente.table('cursadas').select(CAMPOS_CURSADA).eq('id', cursada_id).execute().data

    return filas[0] if filas else {}


def obtener_cursada_vigente(fecha: str) -> dict:
    """Retorna la cursada cuyo período (fecha_inicio..fecha_fin) incluye la fecha dada, o {}."""
    filas = (cliente.table('cursadas').select(CAMPOS_CURSADA)
             .lte('fecha_inicio', fecha)
             .gte('fecha_fin', fecha)
             .order('fecha_inicio', desc=True)
             .limit(1)
             .execute().data)

    return filas[0] if filas else {}


def obtener_cursada_por_materia_anio_cuatri(materia_id: int, anio: int, cuatrimestre: int) -> dict:
    """Retorna la cursada de una materia para un año/cuatrimestre, o {} si no existe."""
    filas = (cliente.table('cursadas').select(CAMPOS_CURSADA)
             .eq('materia_id', materia_id)
             .eq('anio', anio)
             .eq('cuatrimestre', cuatrimestre)
             .limit(1)
             .execute().data)

    return filas[0] if filas else {}


def insertar_materia(codigo: str, nombre: str, descripcion: str | None = None) -> dict:
    """Inserta una materia y retorna la fila creada."""
    fila = {'codigo': codigo, 'nombre': nombre}

    if descripcion is not None:
        fila['descripcion'] = descripcion

    return cliente.table('materias').insert(fila).execute().data[0]


def actualizar_materia(materia_id: int, datos: dict) -> dict:
    """Actualiza una materia y retorna la fila actualizada."""
    filas = cliente.table('materias').update(datos).eq('id', materia_id).execute().data

    return filas[0] if filas else {}


def listar_materias() -> list[dict]:
    """Retorna todas las materias ordenadas por código (catálogo)."""
    return cliente.table('materias').select(CAMPOS_MATERIA).order('codigo').execute().data


def insertar_cursada(materia_id: int, anio: int, cuatrimestre: int,
                     fecha_inicio: str, fecha_fin: str) -> dict:
    """Inserta una cursada y retorna la fila creada."""
    fila = {
        'materia_id':   materia_id,
        'anio':         anio,
        'cuatrimestre': cuatrimestre,
        'fecha_inicio': fecha_inicio,
        'fecha_fin':    fecha_fin,
    }

    return cliente.table('cursadas').insert(fila).execute().data[0]


def actualizar_cursada(cursada_id: int, datos: dict) -> dict:
    """Actualiza una cursada y retorna la fila actualizada."""
    filas = cliente.table('cursadas').update(datos).eq('id', cursada_id).execute().data

    return filas[0] if filas else {}


def obtener_cursada_vigente_por_materia(materia_id: int, fecha: str) -> dict:
    """Retorna la cursada vigente de una materia (período que incluye la fecha), o {}."""
    filas = (cliente.table('cursadas').select(CAMPOS_CURSADA)
             .eq('materia_id', materia_id)
             .lte('fecha_inicio', fecha)
             .gte('fecha_fin', fecha)
             .order('fecha_inicio', desc=True)
             .limit(1)
             .execute().data)

    return filas[0] if filas else {}


def obtener_inscripciones_de_estudiantes(estudiante_ids: list[int]) -> list[dict]:
    """Retorna [{estudiante_id, cursada_id}] de las inscripciones de los estudiantes dados."""
    if not estudiante_ids:
        return []

    return (cliente.table('inscripciones').select('estudiante_id, cursada_id')
            .in_('estudiante_id', estudiante_ids)
            .execute().data)


def insertar_inscripcion(cursada_id: int, estudiante_id: int, recursa: bool, estado: str) -> int:
    """Inserta una inscripción y retorna el id generado."""
    filas = cliente.table('inscripciones').insert({
        'cursada_id':    cursada_id,
        'estudiante_id': estudiante_id,
        'recursa':       recursa,
        'estado':        estado,
        'created_at':    _ahora_iso(),
    }).execute().data

    return filas[0]['id']


def obtener_inscripcion(cursada_id: int, estudiante_id: int) -> dict:
    """Retorna la inscripción del estudiante en la cursada dada, o {} si no existe."""
    filas = (cliente.table('inscripciones')
             .select('id, cursada_id, estudiante_id, recursa, estado, motivo_baja')
             .eq('cursada_id', cursada_id)
             .eq('estudiante_id', estudiante_id)
             .execute().data)

    return filas[0] if filas else {}


def actualizar_estado_inscripcion(inscripcion_id: int, estado: str, motivo_baja: str) -> int:
    """Actualiza el estado (y motivo_baja) de una inscripción. Retorna filas afectadas."""
    filas = cliente.table('inscripciones').update({
        'estado':      estado,
        'motivo_baja': motivo_baja,
        'updated_at':  _ahora_iso(),
    }).eq('id', inscripcion_id).execute().data

    return len(filas)


def insertar_inscripciones_bulk(inscripciones: list[dict]) -> list[dict]:
    """Inserta una lista de inscripciones (alta masiva) y retorna las filas insertadas."""
    if not inscripciones:
        return []

    ahora = _ahora_iso()
    filas = [{**inscripcion, 'created_at': ahora} for inscripcion in inscripciones]

    return cliente.table('inscripciones').insert(filas).execute().data


def buscar_inscripciones_de_cursada(anio: int, cuatrimestre: int, nombre: str = None,
                                    apellido: str = None, padron: str = None,
                                    email: str = None, q: str = None,
                                    cursada_id: int = None) -> list[dict]:
    """
    Retorna las inscripciones de la cursada (anio + cuatrimestre) con los datos del
    estudiante. Con `cursada_id` filtra por la cursada exacta: anio+cuatrimestre
    solos pueden mezclar inscriptos de otra materia del mismo período.

    Búsqueda:
    - `q`: término único con OR sobre el estudiante. Si es numérico busca en
      padrón + email; si no, en nombre + apellido + email (todo `ilike`).
    - `nombre`/`apellido`/`padron`/`email`: filtros por campo (AND). Se ignoran
      si viene `q`.

    Cada fila trae: recursa, estado, motivo_baja y el estudiante embebido.
    """
    consulta = (cliente.table('inscripciones')
                .select('recursa, estado, motivo_baja, '
                        'estudiantes!inner(id, padron, nombre, apellido, email), '
                        'cursadas!inner(anio, cuatrimestre)')
                .eq('cursadas.anio', anio)
                .eq('cursadas.cuatrimestre', cuatrimestre))

    if cursada_id:
        consulta = consulta.eq('cursada_id', cursada_id)

    termino = (q or '').strip()

    if termino:
        consulta = consulta.or_(_cadena_or_busqueda(termino), reference_table='estudiantes')
    else:
        if nombre:
            consulta = consulta.ilike('estudiantes.nombre', f'%{nombre}%')
        if apellido:
            consulta = consulta.ilike('estudiantes.apellido', f'%{apellido}%')
        if padron:
            consulta = consulta.ilike('estudiantes.padron', f'%{padron}%')
        if email:
            consulta = consulta.ilike('estudiantes.email', f'%{email}%')

    return consulta.execute().data


def _cadena_or_busqueda(termino: str) -> str:
    """
    Arma la cadena OR de PostgREST para buscar `termino` sobre el estudiante.

    Numérico → padrón + email; alfabético → nombre + apellido + email. Usa `ilike`
    con comodín `*`. Se sanean los caracteres que rompen la sintaxis del filtro.
    """
    seguro = termino.translate({ord(c): ' ' for c in '(),.'}).strip()
    patron = f'*{seguro}*'

    campos = ('padron', 'email') if seguro.replace(' ', '').isdigit() else ('nombre', 'apellido', 'email')

    return ','.join(f'{campo}.ilike.{patron}' for campo in campos)


def buscar_cursadas(codigo: str = None, anio: int = None, cuatrimestre: int = None) -> list[dict]:
    """
    Retorna las cursadas con su materia (código + nombre), filtrando opcionalmente
    por código de materia (parcial), año y cuatrimestre. Ordena por año y
    cuatrimestre descendente.
    """
    consulta = (cliente.table('cursadas')
                .select('id, anio, cuatrimestre, fecha_inicio, fecha_fin, materias!inner(codigo, nombre)'))

    if codigo:
        consulta = consulta.ilike('materias.codigo', f'%{codigo}%')
    if anio is not None:
        consulta = consulta.eq('anio', anio)
    if cuatrimestre is not None:
        consulta = consulta.eq('cuatrimestre', cuatrimestre)

    return (consulta.order('anio', desc=True)
            .order('cuatrimestre', desc=True)
            .execute().data)


def buscar_bajas_de_estudiantes(estudiante_ids: list[int]) -> list[dict]:
    """
    Retorna el histórico de bajas de los estudiantes dados: inscripciones con
    estado 'baja', con su motivo y el anio/cuatrimestre de la cursada.
    """
    if not estudiante_ids:
        return []

    return (cliente.table('inscripciones')
            .select('estudiante_id, motivo_baja, cursadas(anio, cuatrimestre)')
            .in_('estudiante_id', estudiante_ids)
            .eq('estado', 'baja')
            .execute().data)


def insertar_estudiantes_bulk(estudiantes: list[dict]) -> list[dict]:
    """
    Inserta una lista de estudiantes (alta masiva) y retorna las filas insertadas.

    Cada dict debe traer padron, nombre, apellido, email y password_hash. La API
    setea created_at; updated_at queda null (recién creados).
    """
    if not estudiantes:
        return []

    ahora = _ahora_iso()
    filas = [{**estudiante, 'created_at': ahora} for estudiante in estudiantes]

    return cliente.table('estudiantes').insert(filas).execute().data


def actualizar_password_estudiante(estudiante_id: int, password_hash: str) -> int:
    """Actualiza el password_hash de un estudiante."""
    filas = cliente.table('estudiantes').update(
        {'password_hash': password_hash, 'updated_at': _ahora_iso()}
    ).eq('id', estudiante_id).execute().data

    return len(filas)


def obtener_overrides_estudiante(estudiante_id: int) -> list[dict]:
    """Retorna los overrides de permisos de un estudiante: [{codigo, concedido}]."""
    filas = (cliente.table('estudiantes_permisos')
             .select('concedido, permisos(codigo)')
             .eq('estudiante_id', estudiante_id)
             .execute().data)

    return [{'codigo': fila['permisos']['codigo'], 'concedido': fila['concedido']}
            for fila in filas if fila.get('permisos')]


def reemplazar_overrides_estudiante(estudiante_id: int, overrides: list[dict]) -> None:
    """Reemplaza los overrides de un estudiante. `overrides`: [{permiso_id, concedido}]."""
    cliente.table('estudiantes_permisos').delete().eq('estudiante_id', estudiante_id).execute()

    if overrides:
        cliente.table('estudiantes_permisos').insert(
            [{'estudiante_id': estudiante_id, **override} for override in overrides]
        ).execute()


# ---------------------------------------------------------------
# Asistencia (clases y asistencias)
# ---------------------------------------------------------------

CAMPOS_CLASE      = 'id, cursada_id, fecha, titulo, estado, created_at, updated_at'
CAMPOS_ASISTENCIA = ('id, clase_id, estudiante_id, codigo, estado, metodo, marcado_por, marcado_at, '
                     'enviado, enviado_at, envio_intentos, envio_error, created_at, updated_at')


def obtener_clase_por_id(clase_id: int) -> dict:
    """Retorna la clase con el id dado, o un dict vacío si no existe."""
    filas = cliente.table('clases').select(CAMPOS_CLASE).eq('id', clase_id).execute().data

    return filas[0] if filas else {}


def obtener_clase_por_fecha(cursada_id: int, fecha: str) -> dict:
    """Retorna la clase de una cursada en una fecha (para el alta idempotente), o {}."""
    filas = (cliente.table('clases').select(CAMPOS_CLASE)
             .eq('cursada_id', cursada_id).eq('fecha', fecha).execute().data)

    return filas[0] if filas else {}


def insertar_clase(cursada_id: int, fecha: str, titulo: str) -> dict:
    """Inserta una clase (fecha de toma de asistencia) y retorna la fila creada."""
    filas = cliente.table('clases').insert({
        'cursada_id': cursada_id,
        'fecha':      fecha,
        'titulo':     titulo,
        'created_at': _ahora_iso(),
    }).execute().data

    return filas[0]


def buscar_clases_de_cursada(cursada_id: int) -> list[dict]:
    """Retorna las clases de una cursada (más recientes primero)."""
    return (cliente.table('clases').select(CAMPOS_CLASE)
            .eq('cursada_id', cursada_id)
            .order('fecha', desc=True)
            .execute().data)


def actualizar_estado_clase(clase_id: int, estado: str) -> int:
    """Actualiza el estado de una clase (abierta/cerrada). Retorna filas afectadas."""
    filas = cliente.table('clases').update(
        {'estado': estado, 'updated_at': _ahora_iso()}
    ).eq('id', clase_id).execute().data

    return len(filas)


def insertar_asistencias_bulk(asistencias: list[dict]) -> list[dict]:
    """
    Inserta las asistencias generadas al disparar la toma y retorna las filas.

    Cada dict debe traer clase_id, estudiante_id y codigo. La API setea
    created_at; el resto queda con sus defaults (estado 'pendiente', enviado false).
    """
    if not asistencias:
        return []

    ahora = _ahora_iso()
    filas = [{**asistencia, 'created_at': ahora} for asistencia in asistencias]

    return cliente.table('asistencias').insert(filas).execute().data


def buscar_asistencias_de_clase(clase_id: int, estado: str = None, q: str = None) -> list[dict]:
    """
    Retorna las asistencias de una clase con los datos del estudiante embebidos,
    filtrando opcionalmente por estado y por término de búsqueda `q` (OR sobre el
    estudiante, mismo criterio que el listado de estudiantes).
    """
    consulta = (cliente.table('asistencias')
                .select('id, codigo, estado, metodo, marcado_at, enviado, '
                        'estudiantes!inner(id, padron, nombre, apellido, email)')
                .eq('clase_id', clase_id))

    if estado:
        consulta = consulta.eq('estado', estado)

    termino = (q or '').strip()
    if termino:
        consulta = consulta.or_(_cadena_or_busqueda(termino), reference_table='estudiantes')

    return consulta.execute().data


def buscar_asistencias_por_clases_y_padron(clase_ids: list[int], padron: str = None) -> list[dict]:
    """
    Retorna las asistencias de una lista de clases con los datos del estudiante
    y de la clase embebidos. Opcionalmente filtra por padrón exacto.
    """
    if not clase_ids:
        return []

    consulta = (cliente.table('asistencias')
                .select('id, clase_id, estado, metodo, marcado_at, '
                        'clases!inner(fecha, titulo), '
                        'estudiantes!inner(id, padron, nombre, apellido, email)')
                .in_('clase_id', clase_ids))

    if padron:
        consulta = consulta.eq('estudiantes.padron', padron.strip())

    return consulta.execute().data


def obtener_asistencia_por_codigo(clase_id: int, codigo: str) -> dict:
    """Retorna la asistencia de una clase por su código (QR o tipeado), con el estudiante, o {}."""
    filas = (cliente.table('asistencias')
             .select(CAMPOS_ASISTENCIA + ', estudiantes!inner(id, padron, nombre, apellido, email)')
             .eq('clase_id', clase_id).eq('codigo', codigo).execute().data)

    return filas[0] if filas else {}


def obtener_asistencia_por_padron(clase_id: int, padron: str) -> dict:
    """Retorna la asistencia de una clase por el padrón del estudiante (fallback), con el estudiante, o {}."""
    filas = (cliente.table('asistencias')
             .select(CAMPOS_ASISTENCIA + ', estudiantes!inner(id, padron, nombre, apellido, email)')
             .eq('clase_id', clase_id).eq('estudiantes.padron', padron).execute().data)

    return filas[0] if filas else {}


def obtener_inscriptos_activos_de_cursada(cursada_id: int) -> list[int]:
    """Retorna los ids de estudiantes con inscripción 'cursando' y activos en la cursada."""
    filas = (cliente.table('inscripciones')
             .select('estudiante_id, estudiantes!inner(activo)')
             .eq('cursada_id', cursada_id)
             .eq('estado', 'cursando')
             .eq('estudiantes.activo', True)
             .execute().data)

    return [fila['estudiante_id'] for fila in filas]


def obtener_estudiante_ids_de_clase(clase_id: int) -> list[int]:
    """Retorna los ids de estudiantes que ya tienen asistencia generada en la clase."""
    filas = cliente.table('asistencias').select('estudiante_id').eq('clase_id', clase_id).execute().data

    return [fila['estudiante_id'] for fila in filas]


def marcar_asistencia(asistencia_id: int, estado: str, metodo: str, marcado_por: int) -> int:
    """Marca una asistencia (estado + método + docente que marcó). Retorna filas afectadas."""
    filas = cliente.table('asistencias').update({
        'estado':      estado,
        'metodo':      metodo,
        'marcado_por': marcado_por,
        'marcado_at':  _ahora_iso(),
        'updated_at':  _ahora_iso(),
    }).eq('id', asistencia_id).execute().data

    return len(filas)


def asistencias_de_estudiante(estudiante_id: int) -> list[dict]:
    """Asistencias del estudiante con la clase embebida (cursada, fecha, título)."""
    return (cliente.table('asistencias')
            .select('estado, metodo, marcado_at, '
                    'clase:clases(id, cursada_id, fecha, titulo, estado)')
            .eq('estudiante_id', estudiante_id)
            .execute().data)


def cerrar_asistencias_pendientes(clase_id: int) -> int:
    """Pasa a 'ausente' las asistencias 'pendiente' de una clase. Retorna filas afectadas."""
    from .constants import ESTADO_ASISTENCIA_PENDIENTE, ESTADO_ASISTENCIA_AUSENTE

    filas = (cliente.table('asistencias')
             .update({'estado': ESTADO_ASISTENCIA_AUSENTE, 'updated_at': _ahora_iso()})
             .eq('clase_id', clase_id).eq('estado', ESTADO_ASISTENCIA_PENDIENTE)
             .execute().data)

    return len(filas)


def buscar_asistencias_a_enviar(clase_id: int, max_intentos: int, limite: int) -> list[dict]:
    """
    Retorna el próximo lote de asistencias con el QR pendiente de envío (no
    enviadas y con menos de `max_intentos` intentos), con datos del estudiante.
    """
    return (cliente.table('asistencias')
            .select('id, codigo, envio_intentos, estudiantes!inner(nombre, apellido, email)')
            .eq('clase_id', clase_id)
            .eq('enviado', False)
            .lt('envio_intentos', max_intentos)
            .order('id')
            .limit(limite)
            .execute().data)


def buscar_ids_asistencias_a_enviar(clase_id: int, max_intentos: int) -> list[int]:
    """
    Retorna los ids de todas las asistencias con el QR pendiente de envío (no
    enviadas y con menos de `max_intentos` intentos), para encolarlas al worker.
    """
    filas = (cliente.table('asistencias')
             .select('id')
             .eq('clase_id', clase_id)
             .eq('enviado', False)
             .lt('envio_intentos', max_intentos)
             .order('id')
             .execute().data)

    return [fila['id'] for fila in filas]


def _es_error_de_red(error) -> bool:
    """Indica si el error parece transitorio de red/transporte hacia Supabase."""
    mensaje = str(error).lower()

    return (
        'broken pipe' in mensaje
        or 'connection unexpectedly closed' in mensaje
        or 'connection reset' in mensaje
        or 'remote protocol error' in mensaje
        or 'network is unreachable' in mensaje
        or 'read error' in mensaje
    )


def _recrear_cliente_supabase() -> None:
    """Recrea el cliente global de Supabase ante errores de conexión."""
    global cliente
    cliente = _crear_cliente_supabase()


def _ejecutar_con_reintento(constructor):
    """Ejecuta una consulta de Supabase reintentando en errores de red."""
    intento = 0

    while True:
        try:
            return constructor(cliente).execute()
        except Exception as error:
            intento += 1
            if intento >= ASISTENCIA_DB_MAX_REINTENTOS or not _es_error_de_red(error):
                raise
            logger.warning(f'[db] Error de red en Supabase (intento {intento}/{ASISTENCIA_DB_MAX_REINTENTOS}): {error}')
            time.sleep(ASISTENCIA_DB_BACKOFF_MS / 1000 * (2 ** (intento - 1)))
            _recrear_cliente_supabase()


def registrar_envio_asistencia(asistencia_id: int, enviado: bool, intentos: int, error: str) -> int:
    """Registra el resultado de un intento de envío del QR. Retorna filas afectadas."""
    payload = {
        'enviado':        enviado,
        'envio_intentos': intentos,
        'envio_error':    error,
        'updated_at':     _ahora_iso(),
    }

    if enviado:
        payload['enviado_at'] = _ahora_iso()

    def consulta(cliente_actual):
        return cliente_actual.table('asistencias').update(payload).eq('id', asistencia_id)

    filas = _ejecutar_con_reintento(consulta).data

    return len(filas)


def reencolar_envios_asistencias(clase_id: int, max_intentos: int) -> int:
    """
    Reencola los envíos de QR fallidos definitivos de una clase (no enviados y con
    el máximo de intentos agotado): resetea `envio_intentos`/`envio_error` para
    que el próximo lote los retome. Retorna filas afectadas.
    """
    payload = {'envio_intentos': 0, 'envio_error': None, 'updated_at': _ahora_iso()}

    def consulta(cliente_actual):
        return (cliente_actual.table('asistencias').update(payload)
                .eq('clase_id', clase_id)
                .eq('enviado', False)
                .gte('envio_intentos', max_intentos))

    filas = _ejecutar_con_reintento(consulta).data

    return len(filas)


def contar_asistencias(clase_id: int, estado: str = None, enviado: bool = None,
                       con_error: bool = False, max_intentos: int = None) -> int:
    """Cuenta asistencias de una clase según filtros (para los resúmenes de estado/envío)."""
    consulta = cliente.table('asistencias').select('id', count='exact').eq('clase_id', clase_id)

    if estado is not None:
        consulta = consulta.eq('estado', estado)
    if enviado is not None:
        consulta = consulta.eq('enviado', enviado)
    if con_error and max_intentos is not None:
        consulta = consulta.eq('enviado', False).gte('envio_intentos', max_intentos)

    return consulta.execute().count or 0


# ---------------------------------------------------------------
# Grupos (equipos de una evaluación grupal)
# ---------------------------------------------------------------

CAMPOS_GRUPO = 'id, evaluacion_id, numero, nombre, owner_id, tutor_id, cotutor_id, created_at, updated_at'
CAMPOS_EVALUACION_GRUPO = 'id, cursada_id, nombre, modalidad, criterio, permite_crear_grupos, requiere_corrector'
CAMPOS_EVALUACION = (
    'id, cursada_id, nombre, descripcion, tipo, criterio, peso, modalidad, '
    'visibilidad, requiere_corrector, permite_crear_grupos, created_at, updated_at'
)


def listar_evaluaciones(cursada_id: int) -> list[dict]:
    """Todas las evaluaciones de una cursada, en orden de alta."""
    return (cliente.table('evaluaciones')
            .select(CAMPOS_EVALUACION)
            .eq('cursada_id', cursada_id)
            .order('id')
            .execute().data)


def insertar_evaluacion(datos: dict) -> dict:
    """Inserta una evaluación y retorna la fila creada."""
    filas = cliente.table('evaluaciones').insert({
        **datos,
        'created_at': _ahora_iso(),
    }).execute().data

    return filas[0] if filas else {}


def contar_instancias(evaluacion_ids: list[int]) -> dict:
    """Cuántas filas de evaluacion_instancias hay por evaluación."""
    if not evaluacion_ids:
        return {}

    filas = (cliente.table('evaluacion_instancias')
             .select('evaluacion_id')
             .in_('evaluacion_id', evaluacion_ids)
             .execute().data)
    conteo = {evaluacion_id: 0 for evaluacion_id in evaluacion_ids}

    for fila in filas:
        evaluacion_id = fila.get('evaluacion_id')
        conteo[evaluacion_id] = conteo.get(evaluacion_id, 0) + 1

    return conteo


def listar_evaluaciones_grupales(cursada_id: int) -> list[dict]:
    """Evaluaciones de modalidad grupal de una cursada."""
    return (cliente.table('evaluaciones')
            .select(CAMPOS_EVALUACION_GRUPO)
            .eq('cursada_id', cursada_id)
            .eq('modalidad', 'grupal')
            .order('id')
            .execute().data)


def obtener_evaluacion(evaluacion_id: int) -> dict:
    filas = (cliente.table('evaluaciones')
             .select(CAMPOS_EVALUACION_GRUPO)
             .eq('id', evaluacion_id)
             .execute().data)

    return filas[0] if filas else {}


def actualizar_evaluacion(evaluacion_id: int, datos: dict) -> dict:
    """Actualiza campos de la evaluación y retorna la fila actualizada."""
    payload = {**datos, 'updated_at': _ahora_iso()}
    filas = (cliente.table('evaluaciones')
             .update(payload)
             .eq('id', evaluacion_id)
             .execute().data)

    return filas[0] if filas else {}


def buscar_evaluacion_con_creacion_grupos(cursada_id: int) -> dict:
    """La evaluación de la cursada que tiene habilitada la creación de equipos ({} si ninguna)."""
    filas = (cliente.table('evaluaciones')
             .select(CAMPOS_EVALUACION_GRUPO)
             .eq('cursada_id', cursada_id)
             .eq('permite_crear_grupos', True)
             .limit(1)
             .execute().data)

    return filas[0] if filas else {}


def inscripcion_en_cursada(estudiante_id: int, cursada_id: int) -> dict:
    """La inscripción del alumno en esa cursada, en cualquier estado ({} si no está)."""
    filas = (cliente.table('inscripciones')
             .select('id, estado')
             .eq('estudiante_id', estudiante_id)
             .eq('cursada_id', cursada_id)
             .limit(1)
             .execute().data)

    return filas[0] if filas else {}


def inscripciones_cursando_de(estudiante_id: int) -> list[dict]:
    """Cursadas en las que el alumno está cursando."""
    return (cliente.table('inscripciones')
            .select('cursada_id')
            .eq('estudiante_id', estudiante_id)
            .eq('estado', 'cursando')
            .execute().data)


def proximo_numero_grupo(cursada_id: int) -> int:
    """Primer número de equipo libre en la cursada: el número es propio de cada
    equipo dentro de la cursada, así que el nuevo ocupa el menor que no use
    ningún grupo existente."""
    filas = (cliente.table('grupos')
             .select('numero, evaluaciones!inner(cursada_id)')
             .eq('evaluaciones.cursada_id', cursada_id)
             .execute().data)
    usados = {fila['numero'] for fila in filas}

    return min(set(range(1, len(usados) + 2)) - usados)


def insertar_grupo(evaluacion_id: int, numero: int, nombre: str, owner_id: int,
                   tutor_id=None, cotutor_id=None) -> dict:
    """Inserta un equipo y retorna la fila creada."""
    filas = cliente.table('grupos').insert({
        'evaluacion_id': evaluacion_id,
        'numero':        numero,
        'nombre':        nombre,
        'owner_id':      owner_id,
        'tutor_id':      tutor_id,
        'cotutor_id':    cotutor_id,
        'created_at':    _ahora_iso(),
    }).execute().data

    return filas[0] if filas else {}


def listar_grupos_de_evaluaciones(evaluacion_ids: list[int]) -> list[dict]:
    if not evaluacion_ids:
        return []

    return (cliente.table('grupos')
            .select(CAMPOS_GRUPO)
            .in_('evaluacion_id', evaluacion_ids)
            .order('numero')
            .execute().data)


def obtener_grupo(grupo_id: int) -> dict:
    filas = cliente.table('grupos').select(CAMPOS_GRUPO).eq('id', grupo_id).execute().data

    return filas[0] if filas else {}


def actualizar_grupo(grupo_id: int, datos: dict) -> dict:
    payload = {**datos, 'updated_at': _ahora_iso()}
    filas = cliente.table('grupos').update(payload).eq('id', grupo_id).execute().data

    return filas[0] if filas else {}


def eliminar_grupo(grupo_id: int) -> None:
    """Borra el equipo (miembros y notas_grupo caen por ON DELETE CASCADE)."""
    cliente.table('grupos').delete().eq('id', grupo_id).execute()


def miembros_de_grupos(grupo_ids: list[int]) -> list[dict]:
    """Miembros con los datos del estudiante. Vacío si no hay grupos."""
    if not grupo_ids:
        return []

    return (cliente.table('grupo_estudiantes')
            .select('grupo_id, estudiante_id, estudiantes(id, padron, nombre, apellido)')
            .in_('grupo_id', grupo_ids)
            .execute().data)


def agregar_miembro(grupo_id: int, estudiante_id: int) -> None:
    cliente.table('grupo_estudiantes').insert({
        'grupo_id': grupo_id,
        'estudiante_id': estudiante_id,
        'created_at': _ahora_iso(),
    }).execute()


def quitar_miembro(grupo_id: int, estudiante_id: int) -> None:
    (cliente.table('grupo_estudiantes')
     .delete()
     .eq('grupo_id', grupo_id)
     .eq('estudiante_id', estudiante_id)
     .execute())


def inscriptos_cursando(cursada_id: int) -> list[dict]:
    """Estudiantes con inscripción 'cursando' en la cursada."""
    return (cliente.table('inscripciones')
            .select('estudiante_id, estudiantes!inner(id, padron, nombre, apellido)')
            .eq('cursada_id', cursada_id)
            .eq('estado', 'cursando')
            .execute().data)


# ---------------------------------------------------------------
# Registros (auditoría de acciones)
# ---------------------------------------------------------------

CAMPOS_REGISTRO = 'id, actor_tipo, actor_id, actor_email, accion, descripcion, cursada_id, detalle, created_at'
ACCIONES_ALUMNO_VISIBLES = ('grupos.crear', 'grupos.renombrar')


def insertar_registro(registro: dict) -> None:
    """Persiste una fila de auditoría. Lanza la excepción del cliente si falla."""
    cliente.table('registros').insert(registro).execute()


def _modo_auditoria(accion: str | None, actor_tipo: str | None) -> str:
    """
    Cómo recortar el listado: los docentes entran enteros; de los alumnos, por ahora,
    solo crear o renombrar un equipo.
    """
    if actor_tipo == 'estudiante' and accion and accion not in ACCIONES_ALUMNO_VISIBLES:
        return 'vacio'

    if actor_tipo == 'estudiante':
        return 'alumno'

    if actor_tipo == 'docente':
        return 'docente'

    if accion and accion not in ACCIONES_ALUMNO_VISIBLES:
        return 'docente'

    if accion:
        return 'accion'

    return 'mixto'


def buscar_registros(email: str = None, accion: str = None, actor_tipo: str = None,
                     cursada_id: int = None, ascendente: bool = False,
                     offset: int = 0, limit: int = 50) -> tuple[list[dict], int]:
    """
    Filtra los registros de auditoría (email parcial, acción exacta, tipo de
    actor, cursada), ordenados por fecha, y retorna (página, total).
    De los alumnos solo entran grupos.crear y grupos.renombrar.
    """
    modo = _modo_auditoria(accion, actor_tipo)

    if modo == 'vacio':
        return [], 0

    consulta = cliente.table('registros').select(CAMPOS_REGISTRO, count='exact')

    if email:
        consulta = consulta.ilike('actor_email', f'%{email}%')
    if cursada_id:
        consulta = consulta.eq('cursada_id', cursada_id)

    if modo == 'alumno':
        consulta = consulta.eq('actor_tipo', 'estudiante')
        consulta = consulta.eq('accion', accion) if accion else consulta.in_('accion', list(ACCIONES_ALUMNO_VISIBLES))
    elif modo == 'docente':
        consulta = consulta.eq('actor_tipo', 'docente')
        if accion:
            consulta = consulta.eq('accion', accion)
    elif modo == 'accion':
        consulta = consulta.eq('accion', accion)
    else:
        consulta = consulta.or_(
            'actor_tipo.eq.docente,and(actor_tipo.eq.estudiante,accion.in.(grupos.crear,grupos.renombrar))'
        )

    resultado = (consulta
                 .order('created_at', desc=not ascendente)
                 .order('id', desc=not ascendente)
                 .range(offset, offset + limit - 1)
                 .execute())

    return resultado.data, resultado.count or 0


# ---------------------------------------------------------------
# Instancias de evaluación (fechas/convocatorias donde se rinde o entrega)
# ---------------------------------------------------------------

CAMPOS_INSTANCIA = 'id, evaluacion_id, numero, nombre, fecha, estado, created_at, updated_at'


def instancias_de_evaluaciones(evaluacion_ids: list[int]) -> list[dict]:
    """Instancias de esas evaluaciones, ordenadas por número."""
    if not evaluacion_ids:
        return []

    return (cliente.table('evaluacion_instancias')
            .select(CAMPOS_INSTANCIA)
            .in_('evaluacion_id', evaluacion_ids)
            .order('numero')
            .execute().data)


def buscar_instancias(evaluacion_id: int) -> list[dict]:
    """Instancias de una evaluación ordenadas por número."""
    return (cliente.table('evaluacion_instancias')
            .select(CAMPOS_INSTANCIA)
            .eq('evaluacion_id', evaluacion_id)
            .order('numero')
            .execute().data)


def obtener_instancia(instancia_id: int) -> dict:
    filas = (cliente.table('evaluacion_instancias')
             .select(CAMPOS_INSTANCIA)
             .eq('id', instancia_id)
             .execute().data)

    return filas[0] if filas else {}


def proximo_numero_instancia(evaluacion_id: int) -> int:
    """Siguiente número de instancia dentro de la evaluación (1 si aún no hay)."""
    filas = (cliente.table('evaluacion_instancias')
             .select('numero')
             .eq('evaluacion_id', evaluacion_id)
             .order('numero', desc=True)
             .limit(1)
             .execute().data)

    return filas[0]['numero'] + 1 if filas else 1


def insertar_instancia(evaluacion_id: int, numero: int, nombre: str, fecha) -> dict:
    """Inserta una instancia (nace abierta) y retorna la fila creada."""
    filas = cliente.table('evaluacion_instancias').insert({
        'evaluacion_id': evaluacion_id,
        'numero':        numero,
        'nombre':        nombre,
        'fecha':         fecha,
        'created_at':    _ahora_iso(),
    }).execute().data

    return filas[0]


def actualizar_instancia(instancia_id: int, datos: dict) -> dict:
    """Actualiza nombre/fecha/estado y retorna la fila actualizada."""
    payload = {**datos, 'updated_at': _ahora_iso()}
    filas = (cliente.table('evaluacion_instancias')
             .update(payload)
             .eq('id', instancia_id)
             .execute().data)

    return filas[0] if filas else {}


CAMPOS_NOTA = (
    'id, nota, estado, observaciones, corregido_at, '
    'instancia:evaluacion_instancias(id, numero, nombre, fecha, '
    'evaluacion:evaluaciones(id, nombre, modalidad, criterio, cursada_id)), '
    'corrector:docentes(id, nombre, apellido)'
)


def notas_de_estudiante(estudiante_id: int) -> list[dict]:
    """Las notas individuales del alumno, con su instancia, evaluación y corrector."""
    return (cliente.table('notas')
            .select(CAMPOS_NOTA)
            .eq('estudiante_id', estudiante_id)
            .execute().data)


def grupos_de_estudiante(estudiante_id: int) -> list[dict]:
    """Los equipos del alumno: {grupo: {id, evaluacion_id, nombre}} por membresía."""
    return (cliente.table('grupo_estudiantes')
            .select('grupo:grupos(id, evaluacion_id, nombre)')
            .eq('estudiante_id', estudiante_id)
            .execute().data)


def notas_grupo_de_grupos(grupo_ids: list[int]) -> list[dict]:
    """Las notas de equipo de esos grupos (mismo embed de instancia/corrector que las individuales)."""
    if not grupo_ids:
        return []

    return (cliente.table('notas_grupo')
            .select(f'grupo_id, {CAMPOS_NOTA}')
            .in_('grupo_id', grupo_ids)
            .execute().data)


CAMPOS_NOTA_INSTANCIA = (
    'id, estudiante_id, nota, estado, observaciones, corregido_at, '
    'corrector:docentes(id, nombre, apellido)'
)
CAMPOS_NOTA_GRUPO_INSTANCIA = (
    'id, grupo_id, nota, estado, observaciones, corregido_at, '
    'corrector:docentes(id, nombre, apellido)'
)


def notas_de_instancia(instancia_id: int) -> list[dict]:
    """Las notas individuales cargadas en la instancia, con su corrector."""
    return (cliente.table('notas')
            .select(CAMPOS_NOTA_INSTANCIA)
            .eq('instancia_id', instancia_id)
            .execute().data)


def notas_grupo_de_instancia(instancia_id: int) -> list[dict]:
    """Las notas de equipo cargadas en la instancia, con su corrector."""
    return (cliente.table('notas_grupo')
            .select(CAMPOS_NOTA_GRUPO_INSTANCIA)
            .eq('instancia_id', instancia_id)
            .execute().data)


def notas_de_instancias(instancia_ids: list[int]) -> list[dict]:
    """Notas individuales de esas instancias, con el apellido del corrector."""
    if not instancia_ids:
        return []

    return (cliente.table('notas')
            .select('instancia_id, estudiante_id, nota, estado, corrector:docentes(nombre, apellido)')
            .in_('instancia_id', instancia_ids)
            .execute().data)


def notas_grupo_de_instancias(instancia_ids: list[int]) -> list[dict]:
    """Notas de equipo de esas instancias, con el apellido del corrector."""
    if not instancia_ids:
        return []

    return (cliente.table('notas_grupo')
            .select('instancia_id, grupo_id, nota, estado, corrector:docentes(nombre, apellido)')
            .in_('instancia_id', instancia_ids)
            .execute().data)


def upsert_nota(instancia_id: int, estudiante_id: int, corrector_id, datos: dict) -> dict:
    """Inserta o pisa la nota del alumno en la instancia (unique instancia+estudiante)."""
    filas = (cliente.table('notas')
             .upsert({'instancia_id': instancia_id, 'estudiante_id': estudiante_id,
                      'corrector_id': corrector_id, 'corregido_at': _ahora_iso(),
                      'updated_at': _ahora_iso(), **datos},
                     on_conflict='instancia_id,estudiante_id')
             .execute().data)

    return filas[0] if filas else {}


def upsert_nota_grupo(instancia_id: int, grupo_id: int, corrector_id, datos: dict) -> dict:
    """Inserta o pisa la nota del equipo en la instancia (unique instancia+grupo)."""
    filas = (cliente.table('notas_grupo')
             .upsert({'instancia_id': instancia_id, 'grupo_id': grupo_id,
                      'corrector_id': corrector_id, 'corregido_at': _ahora_iso(),
                      'updated_at': _ahora_iso(), **datos},
                     on_conflict='instancia_id,grupo_id')
             .execute().data)

    return filas[0] if filas else {}


def asignar_corrector_nota(instancia_id: int, estudiante_id: int, corrector_id) -> None:
    """Pisa sólo el corrector de la nota; crea la fila pendiente si no existe."""
    filas = (cliente.table('notas')
             .update({'corrector_id': corrector_id, 'updated_at': _ahora_iso()})
             .eq('instancia_id', instancia_id).eq('estudiante_id', estudiante_id)
             .execute().data)
    if not filas:
        cliente.table('notas').insert({
            'instancia_id': instancia_id, 'estudiante_id': estudiante_id,
            'corrector_id': corrector_id, 'created_at': _ahora_iso(),
        }).execute()


def asignar_corrector_nota_grupo(instancia_id: int, grupo_id: int, corrector_id) -> None:
    """Pisa sólo el corrector de la nota del equipo; crea la fila si no existe."""
    filas = (cliente.table('notas_grupo')
             .update({'corrector_id': corrector_id, 'updated_at': _ahora_iso()})
             .eq('instancia_id', instancia_id).eq('grupo_id', grupo_id)
             .execute().data)
    if not filas:
        cliente.table('notas_grupo').insert({
            'instancia_id': instancia_id, 'grupo_id': grupo_id,
            'corrector_id': corrector_id, 'created_at': _ahora_iso(),
        }).execute()


# ---------------------------------------------------------------
# Métricas de la cursada
# ---------------------------------------------------------------

def inscripciones_de_cursada(cursada_id: int) -> list[dict]:
    """Todas las inscripciones de la cursada ({estudiante_id, estado}), cualquier estado."""
    return (cliente.table('inscripciones')
            .select('estudiante_id, estado')
            .eq('cursada_id', cursada_id)
            .execute().data)


def notas_en_instancias(instancia_ids: list[int]) -> list[dict]:
    """Notas individuales de esas instancias (campos planos para agregación)."""
    if not instancia_ids:
        return []

    return (cliente.table('notas')
            .select('instancia_id, estudiante_id, nota, estado, corrector_id')
            .in_('instancia_id', instancia_ids)
            .execute().data)


def notas_grupo_en_instancias(instancia_ids: list[int]) -> list[dict]:
    """Notas de equipo de esas instancias (campos planos para agregación)."""
    if not instancia_ids:
        return []

    return (cliente.table('notas_grupo')
            .select('instancia_id, grupo_id, nota, estado, corrector_id')
            .in_('instancia_id', instancia_ids)
            .execute().data)
