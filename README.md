# gradebook-api

API REST en **Flask** para la gestión de una cátedra: autenticación propia con **JWT** y control de
acceso por **roles y permisos (RBAC)**. Las personas son **docentes** y **estudiantes** (login por
email). Basada en la arquitectura de `ids-api`.

## Tecnologías

- **Python 3.10+**
- **Flask 3.0.3** + **flask-cors**
- **Supabase** (`supabase-py`) como backend de datos (PostgREST sobre PostgreSQL)
- **PyJWT** (autenticación stateless) + **bcrypt** (hashing de passwords)
- **Upstash Redis** (REST) para rate limiting y cache (opcional, fail-open)
- **python-dotenv** / **Supabase CLI** (entorno local)

Estilo **funcional** (sin clases, DTOs como `dict`) y separación en capas
**routes / services / validators / db**. La capa `db` usa el **cliente de Supabase** (query
builder), no ejecuta SQL crudo desde la app.

## Roles y permisos (RBAC)

- **Roles**: `super_admin` (docente a cargo), `admin` (ayudantes), `superusuario` (colaboradores), `usuario` (estudiantes).
- El rol de seguridad se **deriva**: docente según su cargo (`Profesor` → `super_admin`;
  `Ayudante` → `admin`; `Colaborador` → `superusuario`); estudiante → `usuario`.
- Los **permisos por rol** se configuran en la base (`roles_permisos`), a nivel general.
- Los **overrides por usuario** (`docentes_permisos`, `estudiantes_permisos`) permiten otorgar o
  revocar permisos puntuales por persona.
- **Permiso efectivo** = permisos del rol ∪ otorgados − revocados. El decorador
  `@requiere_permiso('recurso.accion')` los resuelve por request. La matriz rol→permisos se
  **cachea** en Redis (`roles:lista`, `roles:permisos:<codigo>`) y se invalida al cambiar los
  permisos de un rol.
- **Auditoría**: cada mutación exitosa del backoffice (y las futuras acciones propias del
  estudiante) queda registrada en la tabla `registros` con el actor (tipo/id/email), la acción
  codificada, una descripción legible, `detalle` JSONB y la `cursada` asociada. La escritura es
  **fail-open** (`registro.registrar`): nunca rompe la operación de negocio. Se consulta con
  `GET /registros` (`registros.leer`); no hay endpoints de escritura/borrado.

El modelo entidad-relación está en [`db/schema.md`](db/schema.md).

## Estructura del proyecto

```
gradebook-api/
├── app.py                       # Entry point Flask (CORS, API key, rate limit, blueprints)
├── requirements.txt / requirements-dev.txt
├── vercel.json / pytest.ini / conftest.py
├── .env.example
├── scripts/                     # setup_virtualenv/setup_pipenv, backup_db, use_local_db/use_prod_db (.bat/.sh)
├── AGENTS.md / README.md / LICENSE / .gitignore / .gitattributes
├── .agents/skills/              # Skills del proyecto (verify, add-endpoint, ...)
│
├── gradebook_api/
│   ├── constants.py             # Roles, permisos, mapeo cargo→rol, códigos de error
│   ├── config.py                # Configuración de entorno (Supabase, JWT, CORS, Redis)
│   ├── db.py                    # Capa de datos (cliente Supabase)
│   ├── utils.py                 # Validaciones, bcrypt, JWT, @requiere_auth, @requiere_permiso
│   ├── cache.py / ratelimit.py  # Redis (Upstash): cache y rate limiting
│   ├── cola.py                  # Publicación a QStash hacia gradebook-mailer
│   ├── registro.py              # Escritura del registro de auditoría (fail-open)
│   ├── routes/                  # auth, docentes, estudiantes, cursadas, materias, asistencias, roles, grupos, registros, instancias, evaluaciones
│   ├── services/                # auth, docentes, estudiantes, cursadas, materias, clases, asistencias, password_reset, permisos, grupos, registros, instancias, evaluaciones
│   └── validators/              # auth, docentes, estudiantes, cursadas, asistencias, permisos
│
├── db/
│   ├── init_db.sql              # Esquema + seed (roles, permisos, docentes, padrón de estudiantes)
│   └── schema.md                # Diagrama entidad-relación (Mermaid)
├── docs/
│   ├── swagger.yaml             # OpenAPI 3.0
│   ├── flujos.md                # Diagramas de flujos (Mermaid): emails async, envío de QRs, reset
│   └── worker-asincrono-qrs.md  # Contexto y decisiones del worker de emails (QStash → gradebook-mailer)
└── tests/                       # pytest
```

## Configuración

### 1. Variables de entorno

Copiá `.env.example` a `.env` y completá los valores. La API se monta bajo `/gradebook_api`.

| Variable | Descripción |
|----------|-------------|
| `SUPABASE_URL` | URL de la API del proyecto Supabase. |
| `SUPABASE_KEY` | **service_role** key (secreta). |
| `SUPABASE_DB_PASSWORD` | Contraseña de Postgres (no la API key). Sólo la usa `scripts/backup_db.*`. |
| `JWT_SECRET` | Clave de firma de los tokens (usar una propia y larga). |
| `JWT_EXPIRACION_HORAS` | Horas de validez del token (default `8`). |
| `CORS_ORIGINS` | Orígenes permitidos, separados por coma (default `*`). |
| `CACHE_TTL_ROLES` | TTL (seg) del cache de roles/permisos (default `300`). Requiere Upstash. |
| `CACHE_TTL_CURSADAS` | TTL (seg) del cache de cursos (default `300`). |
| `CACHE_TTL_ESTUDIANTES` | TTL (seg) del cache del listado de estudiantes (default `60`; se invalida en cada escritura). |
| `CACHE_TTL_DOCENTES` | TTL (seg) del cache del listado de docentes (default `300`; se invalida en cada escritura). |
| `CACHE_TTL_PERMISOS` | TTL (seg) del cache del catálogo de permisos (default `600`; se invalida al cambiar permisos de rol). |
| `CACHE_TTL_CLASES` | TTL (seg) del cache del listado de clases (default `300`). |
| `CACHE_TTL_ASISTENCIAS` | TTL (seg) del cache del listado de asistencias (default `60`). |
| `API_KEY` | Si tiene valor, exige `X-API-Key` en toda request. Vacío = sin key. |
| `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` | Credenciales Upstash (rate limiting + cache). Vacío = deshabilitado (fail-open). |
| `RATE_LIMIT_MAX` / `RATE_LIMIT_WINDOW` | Límite por IP (default `100`/`60`). |
| `RECAPTCHA_SECRET` / `RECAPTCHA_DISABLED` | Secreto del site key de reCAPTCHA v2 en `/login`; `RECAPTCHA_DISABLED=true` lo saltea (dev/test). |
| `FRONTEND_URL` | Base del frontend para el link de recuperación (default `http://localhost:5001`). |
| `PASSWORD_RESET_TTL` | TTL (seg) del token de recuperación (default `1800`). Requiere Upstash. |
| `ASISTENCIA_LOTE_EMAILS` | Cuántos envíos de QR se simulan por request en modo dev, sin cola (default `15`). |
| `ASISTENCIA_MAX_INTENTOS_ENVIO` | Reintentos de envío por email antes de marcarlo con error (default `3`). |
| `ASISTENCIA_DB_MAX_REINTENTOS` / `ASISTENCIA_DB_BACKOFF_MS` | Reintentos ante errores de red de Supabase y backoff base en ms (default `3`/`100`). |
| `QSTASH_URL` / `QSTASH_TOKEN` | Base regional y token de Upstash QStash. Con `MAIL_WORKER_URL`, los emails (QRs, confirmación, bienvenida, recuperación) se encolan al worker `gradebook-mailer`. Vacías = modo dev (se loguea, no se envía). |
| `MAIL_WORKER_URL` | URL base del worker de emails (ej. `https://gradebook-mailer.vercel.app`). |
| `ASISTENCIA_LOTE_EMAILS_WORKER` | Cuántos QRs lleva cada mensaje encolado (default `5`). |
| `ASISTENCIA_MARCA_ENCOLADO_SEGUNDOS` | TTL de la marca que evita republicar pendientes mientras QStash entrega (default `300`). |
| `ASISTENCIA_LOTE_DELAY_SEGUNDOS` | Delay escalonado entre mensajes del batch de QStash: entrega de a un lote por vez en vez de todo en paralelo, para no saturar el SMTP (default `15`). |

> Los emails los envía el worker `gradebook-mailer` vía SMTP (ver `docs/worker-asincrono-qrs.md`);
> las variables `MAIL_*` van en el worker, no en esta API.

> Ya **no** se usan `ADMIN_USER` / `ADMIN_PASSWORD`: el acceso es contra las tablas `docentes` /
> `estudiantes`.

### 2. Base de datos (Supabase)

Aplicá [`db/init_db.sql`](db/init_db.sql) en tu proyecto Supabase (editor SQL de Studio o `psql`).
Crea el esquema y siembra roles, permisos, su matriz, docentes bootstrap y el padrón de estudiantes.

**Passwords iniciales del seed** (cambiar en el primer acceso):
- **Estudiantes**: su **padrón** es la contraseña. Usuario = email.
- **Docentes**: contraseña inicial **`Prueba123#`**. Usuario = email.

**Backup**: `scripts\backup_db.bat` (Windows) / `scripts/backup_db.sh` (Linux / macOS) corre `supabase db dump`
contra la base remota y deja `backups/backup-<fecha>-{schema,data}.sql` (gitignored). Requiere la
[CLI de Supabase](https://github.com/supabase/cli/releases), Docker corriendo y
`SUPABASE_DB_PASSWORD` en el `.env`.

**Restaurar**: el `-schema.sql` crea las tablas vacías y el `-data.sql` las puebla (incluye los
seeds). Sólo cubre el schema `public` (el `auth` interno de Supabase no se usa: la autenticación
es propia con JWT). Con `psql` y la connection string de la base destino:

```bash
# Destino vacío (proyecto nuevo): schema + datos
psql "<postgresql://postgres:PASS@db.<ref>.supabase.co:5432/postgres>" -f backups/backup-<fecha>-schema.sql
psql "<postgresql://postgres:PASS@db.<ref>.supabase.co:5432/postgres>" -f backups/backup-<fecha>-data.sql
```

Si el destino ya tiene datos, primero recrear el schema para no mezclar (`DROP SCHEMA public
CASCADE; CREATE SCHEMA public;` en el SQL editor de Supabase) y después aplicar ambos archivos.

**Base local para pruebas (Docker)**: en vez de pegarle a producción podés levantar el stack
completo de Supabase local (Postgres + PostgREST) con la CLI:

```bash
supabase start                    # imprime las credenciales locales (API :54321, DB :54322)
# seed del schema + datos iniciales:
docker exec -i supabase_db_gradebook-api psql -U postgres -d postgres < db/init_db.sql   # bash/cmd
# en PowerShell (no soporta '<'): Get-Content db/init_db.sql -Raw | docker exec -i supabase_db_gradebook-api psql -U postgres -d postgres

scripts\use_local_db.bat  / scripts/use_local_db.sh   # .env ← .env.local (apunta a la base local)
scripts\use_prod_db.bat   / scripts/use_prod_db.sh    # .env ← .env.prod (vuelve a producción)
```

El `.env.local` se crea copiando el `.env` y cambiando `SUPABASE_URL=http://127.0.0.1:54321`,
`SUPABASE_KEY` por la `SERVICE_ROLE_KEY` que imprime `supabase start` y
`SUPABASE_DB_PASSWORD=postgres`. Tanto `.env.local` como `.env.prod` están gitignored.
Studio local: <http://127.0.0.1:54323>. La config del stack está commiteada en
`supabase/config.toml`.

Si `.env.local` mantiene las integraciones cloud de prod (`UPSTASH_*`, `QSTASH_*`,
`MAIL_WORKER_URL`), las claves de cache y rate limit no se pisan entre entornos: el prefijo
lleva un namespace derivado de `SUPABASE_URL` (`gradebook-api:cache:<ns>:`). Pero ojo con
los QRs: se encolan al worker real (llegan emails de verdad). Para evitarlo, dejá `QSTASH_*`/
`MAIL_WORKER_URL` vacías en `.env.local` (modo dev: emails logueados).

### 3. Instalación y ejecución

```bash
scripts\setup_virtualenv.bat   # Windows
scripts/setup_virtualenv.sh    # Linux / macOS
# o manualmente
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

La API queda en `http://localhost:5000/gradebook_api`.

### 4. Login

```bash
curl -X POST http://localhost:5000/gradebook_api/login \
  -H "Content-Type: application/json" \
  -d '{"email":"bruno@fi.uba.ar","password":"..."}'
```

La respuesta trae `{token, usuario}`. El `token` se envía como `Authorization: Bearer <token>`.

## Endpoints

Todos bajo el prefijo `/gradebook_api`. Detalle completo en [`docs/swagger.yaml`](docs/swagger.yaml)
y diagramas de los flujos en [`docs/flujos.md`](docs/flujos.md).

| Método | Ruta | Permiso | Descripción |
|--------|------|---------|-------------|
| POST | `/login` | — | Login por email + password. |
| POST | `/password-reset/solicitar` | — | Pide el email de recuperación (respuesta uniforme). |
| POST | `/password-reset/confirmar` | — | Restablece la contraseña con el token de un solo uso. |
| GET | `/me` | (autenticado) | Identidad + permisos efectivos. |
| GET/POST | `/docentes` | `docentes.leer` / `docentes.gestionar` | Listar / crear docentes. |
| GET/PUT/DELETE | `/docentes/{id}` | `docentes.leer` / `docentes.gestionar` | Ver / editar / eliminar. |
| PUT | `/docentes/{id}/permisos` | `permisos.asignar` | Overrides de permisos del docente. |
| GET | `/estudiantes` | `estudiantes.leer` | Estudiantes de una cursada (`?anio=&cuatrimestre=` + búsqueda `q` (OR: numérico→padrón/email, alfabético→nombre/apellido/email) o filtros `nombre/apellido/padron/email` + paginación `_offset/_limit`); incluye `recursa`, `estado`, `motivos_baja` y `_links` (HATEOAS). |
| POST | `/estudiantes` | `estudiantes.gestionar` | Crear estudiante e inscribirlo en la cursada del `cursada_id` opcional (la seleccionada en el panel; por defecto la vigente). |
| POST | `/estudiantes/csv` | `estudiantes.gestionar` | Alta masiva por CSV (export SIU; password = padrón) + inscripción en la cursada del campo `cursada_id` (por defecto la vigente). |
| GET/PUT | `/estudiantes/{id}` | `estudiantes.leer` / `estudiantes.gestionar` | Ver / editar. |
| POST | `/estudiantes/{id}/baja` | `estudiantes.gestionar` | Baja lógica / abandono (`{estado, motivo?, cursada_id?}`; `motivo` obligatorio si `baja`; por defecto la cursada vigente; abandono/baja lo saca del equipo de la evaluación abierta). |
| POST | `/estudiantes/{id}/reactivacion` | `estudiantes.reactivar` | Reactiva la inscripción (`{cursada_id?}`; por defecto la vigente; solo si está en `baja`). |
| PUT | `/estudiantes/{id}/permisos` | `permisos.asignar` | Overrides de permisos del estudiante. |
| GET | `/cursadas` | `cursadas.leer` | Lista cursos/cursadas (filtros `codigo/anio/cuatrimestre` + paginación); expone código, nombre, año, cuatrimestre, fechas y `vigente` (si transcurre hoy). |
| POST | `/cursadas` | `cursadas.crear` | Alta de cursada (`{codigo, nombre, anio, cuatrimestre, fecha_inicio, fecha_fin}`); crea la materia si el código no existe. |
| PUT | `/cursadas/{id}` | `cursadas.modificar` | Edita una cursada; si cambia `nombre`, renombra la materia globalmente. |
| GET | `/materias` | `cursadas.leer` | Catálogo de materias (`{id, codigo, nombre, descripcion}`), ordenado por código. |
| GET | `/cursadas/{id}/grupos` | `estudiantes.leer` | Equipos de las evaluaciones grupales de la cursada (tutor + cantidad de integrantes). |
| GET/PUT | `/grupos/{id}` | `estudiantes.leer` / `estudiantes.modificar` | Detalle (integrantes, candidatos, otros equipos de la evaluación) / renombrar (`{nombre}`). |
| PUT | `/grupos/tutores` | `estudiantes.modificar` | Asigna tutores en lote (`{asignaciones: [{grupo_id, tutor_id|null, cotutor_id?}]}`; el tutor es Profesor/Ayudante y el cotutor Colaborador/Ayudante que no tutoree otro equipo de la evaluación). |
| POST | `/grupos/{id}/integrantes` | `estudiantes.modificar` | Suma un alumno que esté cursando y no integre otro equipo de la evaluación. |
| DELETE | `/grupos/{id}/integrantes/{estudianteId}` | `estudiantes.modificar` | Echa a un integrante (el equipo no puede quedar sin owner). |
| POST | `/grupos/{id}/integrantes/{estudianteId}/transferir` | `estudiantes.modificar` | Mueve al alumno a otro equipo de la misma evaluación (`{grupo_destino_id}`; si era el último integrante, el equipo origen se borra y devuelve `origen_eliminado`). |
| GET/POST/PUT | `/me/equipo` | (alumno) | El equipo del alumno en la evaluación con creación habilitada / lo crea (`{nombre, padrones?}`, queda owner) / el owner lo renombra (`{nombre}`). Solo mientras la creación esté abierta. |
| POST | `/me/equipo/salir` | (alumno) | Deja el equipo; si es owner y hay otros, la corona pasa a otro integrante (no puede quedar sin owner). |
| POST | `/me/equipo/integrantes` | (alumno) | El owner suma un alumno por padrón (`{padron}`; tiene que estar cursando y no tener equipo). |
| GET | `/me/notas` | (alumno) | Sus calificaciones: individuales + las de los equipos que integra. Cada ítem trae evaluación, instancia (número/nombre/fecha), nota o estado, observaciones, corrector y equipo. |
| GET | `/me/calificaciones` | (alumno) | El perfil de notas que ve el docente, de la cursada que el alumno está cursando (la vigente; si ninguna, la más reciente). |
| GET | `/me/asistencias` | (alumno) | Sus asistencias en la cursada (clase con fecha/título + estado/método) con resumen por estado. |
| GET | `/me/companeros` | (alumno) | Compañeros cursando su misma cursada (padrón, nombre, equipo actual en la evaluación con creación abierta) para armar equipo. |
| GET | `/cursadas/{id}/estudiantes/{id}/calificaciones` | `notas.leer` | Perfil de notas del alumno: una categoría por evaluación con `visibilidad` habilitada, una celda por instancia (en grupales, la nota del equipo). |
| GET | `/cursadas/{id}/vista` | `notas.leer` | Planilla de la cursada (`{categorias, alumnos}`): cada inscripto con estado y la celda (`nota`, `estado`, `corrector`, `corrector_id`, `equipo_id` en grupales) de cada instancia habilitada; en grupales la celda muestra la nota del integrante si existe, si no la del equipo. `?q=` busca por nombre/apellido/padrón/mail. |
| GET/PUT | `/instancias/{id}/notas` | `notas.leer` / `evaluaciones.gestionar` | Ítems a calificar (alumnos inscriptos o equipos) con su nota o pendiente / carga masiva (`{notas: [{estudiante_id\|grupo_id, nota?, estado?, observaciones?, corrector_id?}]}`, upsert). En evaluación grupal, `grupo_id` carga la nota del equipo y `estudiante_id` la de un integrante cursando. `corrector_id`: ausente = docente autenticado, `null` desasigna; una entrada sin nota/estado sólo (re)asigna el corrector. Solo en instancias `abierta` (409 si está cerrada). |
| GET | `/cursadas/{id}/metricas` | `metricas.leer` | Estadísticas del dashboard: inscripciones por estado + `promocionados` (cursando con todas las obligatorias aprobadas en su última instancia), rendidos/pendientes/promedio/correcciones por instancia, equipos y tutores. |
| GET/POST | `/cursadas/{id}/evaluaciones` | `evaluaciones.leer` / `evaluaciones.gestionar` | Categorías de la cursada con cantidad de instancias / crea una (`{nombre, tipo, criterio, peso, modalidad, instancias, requiere_corrector?}`; arranca deshabilitada y con `instancias` instancias numeradas). |
| GET/POST | `/evaluaciones/{id}/instancias` | `evaluaciones.leer` / `evaluaciones.gestionar` | Instancias de la evaluación (fechas/convocatorias donde se rinde) ordenadas por número / crea una abierta (`{nombre, fecha?}`; el `numero` se asigna solo). |
| PUT | `/evaluaciones/{id}/crear-grupos` | `grupos.habilitar` (solo `super_admin`) | Abre/cierra la creación de equipos por los alumnos (`{habilitado}`); solo una evaluación de la cursada puede tenerla abierta: al abrir otra, la anterior se cierra y sus equipos se copian (snapshot). |
| PUT | `/evaluaciones/{id}/visibilidad` | `evaluaciones.gestionar` | Habilita o deshabilita la categoría (`{visibilidad: habilitado\|deshabilitado}`); las deshabilitadas no aparecen en el perfil de notas del alumno. |
| PUT | `/instancias/{id}` | `evaluaciones.gestionar` | Edita `nombre`/`fecha`/`estado` (`abierta`\|`cerrada`) de la instancia; `fecha: null` la limpia. |
| POST | `/cursadas/{id}/clases` | `asistencias.gestionar` | Dispara la toma de una fecha (`{fecha, titulo?}`): crea la clase y genera un QR por estudiante inscripto/activo. Idempotente. |
| GET | `/cursadas/{id}/clases` | `asistencias.leer` | Lista las clases con toma de asistencia de la cursada (paginado). |
| GET | `/clases` | `asistencias.leer` | Clases de una materia (`?materia=` obligatorio, `?cursada=` opcional; paginado). |
| GET | `/asistencias` | `asistencias.leer` | Busca asistencias por `materia` (+ `cursada`, fechas, `padron`). |
| POST | `/clases/{id}/enviar-qrs` | `asistencias.gestionar` | Encola el envío de los QRs pendientes al worker `gradebook-mailer` (QStash). En modo dev (sin cola) simula y marca enviados en lotes de `limite`. `reintentar=true` reencola los fallidos. Reanudable. |
| GET | `/clases/{id}/envio` | `asistencias.leer` | Progreso del envío (`total/enviados/con_error/quedan/completo`). |
| POST | `/clases/{id}/marcar` | `asistencias.gestionar` | Marca presente por `{codigo}` (QR o tipeado + `manual`) o `{padron}`. |
| GET | `/clases/{id}/asistencias` | `asistencias.leer` | Listado de asistencias de la clase (filtros `estado`, `q` + paginación). |
| POST | `/clases/{id}/cerrar` | `asistencias.gestionar` | Cierra la clase: los pendientes pasan a ausentes. |
| GET | `/roles` | `roles.gestionar` | Roles con sus permisos. |
| GET | `/permisos` | `roles.gestionar` | Catálogo de permisos. |
| PUT | `/roles/{codigo}/permisos` | `roles.gestionar` | Reemplaza los permisos de un rol. |
| GET | `/registros` | `registros.leer` | Auditoría de acciones (filtros `email`, `accion`, `tipo` docente/estudiante, `cursada`; `_orden=asc|desc`, default `desc`; paginación). Cada fila trae `rol` del actor (cargo o `Alumno`); de los alumnos solo se listan `grupos.crear`/`grupos.renombrar`. |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
python -m compileall -q gradebook_api app.py
```

Los tests cubren funciones puras (validadores, servicios con la `db` mockeada, rutas con
`test_client` y JWT real) y no hacen llamadas de red.

## Deploy

Vercel: función Python sobre `app.py` (ver `vercel.json`). Variables de entorno en el dashboard de
Vercel (no vía `.env`).
