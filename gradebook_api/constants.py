from datetime import date  # noqa: F401  (disponible para constantes de dominio con fechas)
import os 

# URL base de la API
BASE_URL = '/gradebook_api'

# ---------------------------------------------------------------
# Roles y permisos (RBAC)
# ---------------------------------------------------------------

# Códigos de rol de seguridad (viajan en el JWT y se usan en roles_permisos)
ROL_SUPER_ADMIN = 'super_admin'   # docente a cargo de la materia (Profesor)
ROL_ADMIN       = 'admin'         # ayudantes (Ayudante)
ROL_SUPERUSUARIO = 'superusuario' # colaboradores (Colaborador)
ROL_USUARIO     = 'usuario'       # estudiantes

ROLES = (ROL_SUPER_ADMIN, ROL_ADMIN, ROL_SUPERUSUARIO, ROL_USUARIO)

# Cargos de cátedra válidos para los docentes
CARGOS_DOCENTE = ('Profesor', 'Ayudante', 'Colaborador')

# Prefijos de apellidos compuestos ('Lo Iacono', 'Di Matteo', 'De la Fuente'):
# al abreviar un apellido se conserva el prefijo junto a la palabra que le sigue
PREFIJOS_APELLIDO = frozenset({
    'de', 'del', 'di', 'da', 'do', 'dos', 'das', 'du',
    'la', 'las', 'le', 'lo', 'los',
    'van', 'von', 'der', 'den', 'ten', 'ter',
    'san', 'santa', 'st', 'mc', 'mac',
})

# Cuatrimestres válidos de una cursada
CUATRIMESTRES = (1, 2)

# Estados posibles de una inscripción a una cursada
ESTADO_INSCRIPCION_CURSANDO = 'cursando'
ESTADO_INSCRIPCION_ABANDONO = 'abandono'
ESTADO_INSCRIPCION_BAJA     = 'baja'
ESTADOS_INSCRIPCION         = (ESTADO_INSCRIPCION_CURSANDO, ESTADO_INSCRIPCION_ABANDONO, ESTADO_INSCRIPCION_BAJA)
ESTADO_INSCRIPCION_DEFAULT  = ESTADO_INSCRIPCION_CURSANDO
ESTADOS_BAJA_ABANDONO       = (ESTADO_INSCRIPCION_BAJA, ESTADO_INSCRIPCION_ABANDONO)

# Asistencia
# Estados de una clase con toma de asistencia
ESTADO_CLASE_ABIERTA = 'abierta'
ESTADO_CLASE_CERRADA = 'cerrada'
ESTADOS_CLASE        = (ESTADO_CLASE_ABIERTA, ESTADO_CLASE_CERRADA)

# Estados de la asistencia de un estudiante en una clase
ESTADO_ASISTENCIA_PENDIENTE = 'pendiente'
ESTADO_ASISTENCIA_PRESENTE  = 'presente'
ESTADO_ASISTENCIA_AUSENTE   = 'ausente'
ESTADOS_ASISTENCIA          = (ESTADO_ASISTENCIA_PENDIENTE, ESTADO_ASISTENCIA_PRESENTE, ESTADO_ASISTENCIA_AUSENTE)

# Método por el que se marcó una asistencia
METODO_ASISTENCIA_QR     = 'qr'
METODO_ASISTENCIA_MANUAL = 'manual'
METODO_ASISTENCIA_PADRON = 'padron'

# Código corto y legible del QR (también tipeable como fallback). Alfabeto sin
# caracteres ambiguos (sin 0/O/1/I/L).
ASISTENCIA_CODIGO_ALFABETO = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
ASISTENCIA_CODIGO_LARGO    = 8

# Paginación (query params _offset / _limit)
MIN_OFFSET     = 0
MIN_LIMIT      = 1
DEFAULT_OFFSET = '0'
DEFAULT_LIMIT  = '10'

# El rol RBAC del docente se DERIVA de su cargo (no se guarda en la base).
CARGO_A_ROL = {
    'Profesor':    ROL_SUPER_ADMIN,
    'Ayudante':    ROL_ADMIN,
    'Colaborador': ROL_SUPERUSUARIO,
}

# Tipos de sujeto autenticable (viaja en el JWT como `tipo`)
TIPO_DOCENTE    = 'docente'
TIPO_ESTUDIANTE = 'estudiante'

# El rol RBAC del estudiante es siempre 'usuario'.
ROL_ESTUDIANTE = ROL_USUARIO

# Catálogo de permisos (código = recurso.accion). Fuente de verdad del seed en
# db/init_db.sql; acá se listan para referenciarlos sin literales sueltos.
PERMISO_DOCENTES_LEER         = 'docentes.leer'
PERMISO_DOCENTES_GESTIONAR    = 'docentes.gestionar'
PERMISO_ESTUDIANTES_LEER      = 'estudiantes.leer'
PERMISO_ESTUDIANTES_CREAR     = 'estudiantes.crear'
PERMISO_ESTUDIANTES_MODIFICAR  = 'estudiantes.modificar'
PERMISO_ESTUDIANTES_ELIMINAR  = 'estudiantes.eliminar'
PERMISO_ESTUDIANTES_REACTIVAR = 'estudiantes.reactivar'
PERMISO_CURSADAS_LEER         = 'cursadas.leer'
PERMISO_CURSADAS_CREAR        = 'cursadas.crear'
PERMISO_CURSADAS_MODIFICAR    = 'cursadas.modificar'
PERMISO_ASISTENCIAS_LEER      = 'asistencias.leer'
PERMISO_ASISTENCIAS_GESTIONAR = 'asistencias.gestionar'
PERMISO_NOTAS_LEER            = 'notas.leer'
PERMISO_METRICAS_LEER         = 'metricas.leer'
PERMISO_EVALUACIONES_LEER     = 'evaluaciones.leer'
PERMISO_EVALUACIONES_GESTIONAR = 'evaluaciones.gestionar'
PERMISO_GRUPOS_HABILITAR      = 'grupos.habilitar'
PERMISO_ROLES_LEER            = 'roles.leer'
PERMISO_ROLES_GESTIONAR       = 'roles.gestionar'
PERMISO_PERMISOS_ASIGNAR      = 'permisos.asignar'
PERMISO_REGISTROS_LEER        = 'registros.leer'

# ---------------------------------------------------------------
# Acciones auditables (tabla `registros`)
#
# Código estable de cada acción que deja huella (`recurso.verbo`). Algunos
# coinciden con el permiso que la exige (cursadas.crear, estudiantes.baja);
# otros describen una operación sin permiso propio (enviar QRs, cerrar toma).
# ---------------------------------------------------------------

ACCION_DOCENTE_CREAR         = 'docentes.crear'
ACCION_DOCENTE_EDITAR        = 'docentes.editar'
ACCION_DOCENTE_ELIMINAR      = 'docentes.eliminar'
ACCION_DOCENTE_PERMISOS      = 'docentes.permisos'
ACCION_ESTUDIANTE_CREAR      = 'estudiantes.crear'
ACCION_ESTUDIANTE_EDITAR     = 'estudiantes.editar'
ACCION_ESTUDIANTE_BAJA       = 'estudiantes.baja'
ACCION_ESTUDIANTE_ABANDONO   = 'estudiantes.abandono'
ACCION_ESTUDIANTE_REACTIVAR  = 'estudiantes.reactivar'
ACCION_ESTUDIANTE_PERMISOS   = 'estudiantes.permisos'
ACCION_ESTUDIANTES_CSV       = 'estudiantes.csv'
ACCION_CURSADA_CREAR         = 'cursadas.crear'
ACCION_CURSADA_EDITAR        = 'cursadas.editar'
ACCION_ROL_PERMISOS          = 'roles.permisos'
ACCION_CLASE_TOMAR           = 'asistencia.tomar'
ACCION_CLASE_ENVIAR_QRS      = 'asistencia.enviar_qrs'
ACCION_CLASE_CERRAR          = 'asistencia.cerrar'
ACCION_GRUPO_CREAR           = 'grupos.crear'
ACCION_GRUPO_TUTORES         = 'grupos.tutores'
ACCION_GRUPO_RENOMBRAR       = 'grupos.renombrar'
ACCION_GRUPO_AGREGAR         = 'grupos.integrante.agregar'
ACCION_GRUPO_ECHAR           = 'grupos.integrante.echar'
ACCION_GRUPO_TRANSFERIR      = 'grupos.integrante.transferir'
ACCION_GRUPO_SALIR           = 'grupos.integrante.salir'
ACCION_INSTANCIA_CREAR       = 'instancias.crear'
ACCION_INSTANCIA_EDITAR      = 'instancias.editar'
ACCION_INSTANCIA_CERRAR      = 'instancias.cerrar'
ACCION_EVALUACION_GRUPOS     = 'evaluaciones.grupos'
ACCION_EVALUACION_CREAR      = 'evaluaciones.crear'
ACCION_EVALUACION_VISIBILIDAD = 'evaluaciones.visibilidad'
ACCION_NOTAS_CARGA           = 'notas.cargar'

# ---------------------------------------------------------------
# Instancias de evaluación (fechas/convocatorias donde se rinde o entrega)
# ---------------------------------------------------------------

ESTADO_INSTANCIA_ABIERTA = 'abierta'
ESTADO_INSTANCIA_CERRADA = 'cerrada'
ESTADOS_INSTANCIA        = (ESTADO_INSTANCIA_ABIERTA, ESTADO_INSTANCIA_CERRADA)

MAXIMO_NOMBRE_INSTANCIA = 80

# ---------------------------------------------------------------
# Longitudes de campos
# ---------------------------------------------------------------

MAXIMO_NOMBRE         = 100
MAXIMO_APELLIDO       = 100
MAXIMO_PADRON         = 20
MAXIMO_CODIGO_MATERIA = 20
MAXIMO_NOMBRE_MATERIA = 150

MINIMO_ANIO_CURSADA = 1900
MAXIMO_ANIO_CURSADA = 9999

# Formato de fecha ISO (YYYY-MM-DD) usado internamente y en el JSON de la API
FECHA_ISO_FORMATO = '%Y-%m-%d'

# ---------------------------------------------------------------
# Códigos de error
# ---------------------------------------------------------------

ERROR_CODE_INVALID_BODY        = 'invalid.body'
ERROR_CODE_INVALID_MIN_VALUE   = 'invalid.min.value'
ERROR_CODE_INVALID_MAX_VALUE   = 'invalid.max.value'
ERROR_CODE_INVALID_EMAIL       = 'invalid.email.format'
ERROR_CODE_INVALID_BOOL        = 'invalid.bool'
ERROR_CODE_INVALID_CARGO       = 'invalid.cargo.docente'
ERROR_CODE_CREDENCIALES        = 'invalid.credentials'
ERROR_CODE_API_KEY_INVALIDA    = 'api.key.invalid'
ERROR_CODE_RATE_LIMIT          = 'rate.limit.exceeded'
ERROR_CODE_TOKEN_FALTANTE      = 'auth.token.missing'
ERROR_CODE_TOKEN_INVALIDO      = 'auth.token.invalid'
ERROR_CODE_TOKEN_EXPIRADO      = 'auth.token.expired'
ERROR_CODE_SIN_PERMISO         = 'auth.forbidden'
ERROR_CODE_DOCENTE_NOT_FOUND   = 'docente.not.found'
ERROR_CODE_ESTUDIANTE_NOT_FOUND = 'estudiante.not.found'
ERROR_CODE_EMAIL_DUPLICADO     = 'email.duplicated'
ERROR_CODE_PADRON_DUPLICADO    = 'padron.duplicated'
ERROR_CODE_ROL_NOT_FOUND       = 'rol.not.found'
ERROR_CODE_PERMISO_NOT_FOUND   = 'permiso.not.found'
ERROR_CODE_ARCHIVO_FALTANTE    = 'file.missing'
ERROR_CODE_CSV_INVALIDO        = 'invalid.csv'
ERROR_CODE_INVALID_CUATRIMESTRE = 'invalid.cuatrimestre'
ERROR_CODE_CURSADA_VIGENTE_NOT_FOUND = 'cursada.vigente.not.found'
ERROR_CODE_INVALID_ESTADO_INSCRIPCION = 'invalid.estado.inscripcion'
ERROR_CODE_INSCRIPCION_NOT_FOUND = 'inscripcion.not.found'
ERROR_CODE_REACTIVACION_INVALIDA = 'reactivacion.invalida'
ERROR_CODE_TOKEN_RESET_INVALIDO = 'reset.token.invalido'
ERROR_CODE_MATERIA_NOT_FOUND    = 'materia.not.found'
ERROR_CODE_CURSADA_NOT_FOUND    = 'cursada.not.found'
ERROR_CODE_CURSADA_DUPLICADA    = 'cursada.duplicated'
ERROR_CODE_CLASE_NOT_FOUND      = 'clase.not.found'
ERROR_CODE_CLASE_FECHA_INVALIDA = 'clase.fecha.fuera.de.cursada'
ERROR_CODE_CLASE_CERRADA        = 'clase.cerrada'
ERROR_CODE_FECHA_RANGO_INVALIDO = 'invalid.fecha.rango'
ERROR_CODE_FECHA_INICIO_POSTERIOR_FIN = 'invalid.fecha.inicio.posterior.fin'
ERROR_CODE_FECHA_CUATRIMESTRE_INVALIDA = 'invalid.fecha.cuatrimestre'
ERROR_CODE_ASISTENCIA_NOT_FOUND = 'asistencia.not.found'
ERROR_CODE_ASISTENCIA_MARCAR_BODY = 'asistencia.marcar.body.invalido'

ERROR_CODE_GRUPO_NOT_FOUND = 'grupo.not.found'
ERROR_CODE_GRUPO_MIEMBRO   = 'grupo.miembro.invalido'
ERROR_CODE_EVALUACION_NOT_FOUND = 'evaluacion.not.found'
ERROR_CODE_INSTANCIA_NOT_FOUND  = 'instancia.not.found'
ERROR_CODE_INSTANCIA_CERRADA    = 'instancia.cerrada'
ERROR_CODE_INVALID_ESTADO_INSTANCIA = 'invalid.estado.instancia'
ERROR_CODE_NOTA_INVALIDA          = 'nota.invalida'
ERROR_CODE_EVALUACION_NO_GRUPAL = 'evaluacion.no.grupal'
ERROR_CODE_GRUPOS_CERRADOS      = 'grupos.creacion.cerrada'
ERROR_CODE_GRUPO_OWNER     = 'grupo.owner'
ERROR_CODE_GRUPO_TUTOR     = 'grupo.tutor.invalido'

# Mensaje uniforme del pedido de recuperación (no revela si el email existe)
MENSAJE_RESET_SOLICITADO = 'Si el email está registrado, te enviamos un enlace para restablecer la contraseña.'

RECAPTCHA_SECRET = os.getenv('RECAPTCHA_SECRET', '')
RECAPTCHA_DISABLED = os.getenv('RECAPTCHA_DISABLED', 'false').lower() == 'true'
RECAPTCHA_VERIFY_URL = 'https://www.google.com/recaptcha/api/siteverify'

ERROR_CODE_RECAPTCHA_FALTANTE = 'recaptcha.missing'
ERROR_CODE_RECAPTCHA_INVALIDO = 'recaptcha.invalid'
