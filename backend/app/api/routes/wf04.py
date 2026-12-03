from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.projects import authorized_projects_statement
from app.api.routes.solicitudes import require_analista
from app.auth.dependencies import AuthContext
from app.core.errors import APIError
from app.db.session import get_db
from app.models.auth import Proyecto
from app.models.solicitudes import Estado, SolicitudInicial
from app.models.wf04 import Aclaracion, Incidencia, Propuesta
from app.schemas.wf04 import (
    AclaracionAlta,
    AclaracionOut,
    DecisionPropuesta,
    IncidenciaManual,
    IncidenciaOut,
    ListadoPropuestas,
    PropuestaEditar,
    PropuestaOut,
)
from app.services.wf04 import (
    agregar_aclaracion,
    analizar_solicitud,
    confirmar_propuesta,
    descartar_propuesta,
    editar_propuesta,
    registrar_incidencia_manual,
)

router = APIRouter(tags=["revisión de propuestas"])


def _proyectos_analista(id_usuario: UUID):
    return authorized_projects_statement(
        id_usuario, required_role="Analista"
    ).with_only_columns(Proyecto.id).correlate(None)


def _solicitud_visible(db: Session, id_usuario: UUID, id_solicitud: UUID) -> SolicitudInicial:
    solicitud = db.scalar(
        select(SolicitudInicial).where(
            SolicitudInicial.id == id_solicitud,
            SolicitudInicial.id_usuario_registrado == id_usuario,
            SolicitudInicial.id_proyecto.in_(_proyectos_analista(id_usuario)),
        )
    )
    if solicitud is None:
        raise APIError(404, "SOLICITUD_NO_ENCONTRADA", "La solicitud no existe.")
    return solicitud


def _propuesta_visible(db: Session, id_usuario: UUID, id_propuesta: UUID) -> Propuesta:
    propuesta = db.scalar(
        select(Propuesta)
        .join(SolicitudInicial, SolicitudInicial.id == Propuesta.id_solicitud_inicial)
        .where(
            Propuesta.id == id_propuesta,
            SolicitudInicial.id_usuario_registrado == id_usuario,
            SolicitudInicial.id_proyecto.in_(_proyectos_analista(id_usuario)),
        )
    )
    if propuesta is None:
        raise APIError(404, "PROPUESTA_NO_ENCONTRADA", "La propuesta no existe.")
    return propuesta


def _incidencia_out(
    db: Session, incidencia: Incidencia, nombre_estado: str | None = None
) -> IncidenciaOut:
    if nombre_estado is None:
        nombre_estado = db.scalar(select(Estado.nombre).where(Estado.id == incidencia.id_estado))
    if nombre_estado is None:
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.")
    return IncidenciaOut(
        id=incidencia.id,
        idSolicitudInicial=incidencia.id_solicitud_inicial,
        idPropuesta=incidencia.id_propuesta,
        titulo=incidencia.titulo,
        tipo=incidencia.tipo,
        descripcion=incidencia.descripcion,
        estado=nombre_estado,
        prioridad=incidencia.prioridad,
        idResponsable=incidencia.id_responsable,
        fechaRegistro=incidencia.fecha_registro,
    )


def _listado_propuestas(db: Session, id_solicitud: UUID) -> ListadoPropuestas:
    filas = db.execute(
        select(Propuesta, Estado.nombre)
        .join(Estado, Estado.id == Propuesta.id_estado)
        .where(
            Propuesta.id_solicitud_inicial == id_solicitud,
            Estado.categoria == "propuesta",
        )
        .order_by(Propuesta.fecha_analisis, Propuesta.id)
    ).all()
    return ListadoPropuestas(
        propuestas=[
            PropuestaOut(
                id=propuesta.id,
                idSolicitudInicial=propuesta.id_solicitud_inicial,
                titulo=propuesta.titulo,
                tipo=propuesta.tipo,
                descripcion=propuesta.descripcion,
                preguntasSugeridas=propuesta.preguntas_sugeridas,
                fechaAnalisis=propuesta.fecha_analisis,
                estado=estado,
                version=propuesta.version,
            )
            for propuesta, estado in filas
        ]
    )


@router.get(
    "/api/solicitudes/{id_solicitud}/propuestas",
    response_model=ListadoPropuestas,
    responses={401: {"description": "Sesión requerida o inválida"}, 403: {"description": "Rol no permitido"}, 404: {"description": "Solicitud inexistente o no accesible"}},
)
def listar_propuestas(
    id_solicitud: UUID,
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> ListadoPropuestas:
    _solicitud_visible(db, contexto.user.id, id_solicitud)
    return _listado_propuestas(db, id_solicitud)


@router.post(
    "/api/solicitudes/{id_solicitud}/analizar",
    response_model=ListadoPropuestas,
    status_code=201,
    responses={
        200: {"model": ListadoPropuestas, "description": "Resultado vacío o análisis ya completado con la misma clave"},
        401: {"description": "Sesión requerida o inválida"},
        403: {"description": "Rol no permitido o análisis deshabilitado"},
        404: {"description": "Solicitud inexistente o no accesible"},
        409: {"description": "Estado incompatible, análisis en curso o conflicto de idempotencia"},
        422: {"description": "Identificador o clave inválida"},
        429: {"description": "Límite temporal de uso"},
        502: {"description": "Respuesta inválida o análisis rechazado"},
        503: {"description": "IA no disponible, sin configurar o con el límite de gasto alcanzado"},
        504: {"description": "Tiempo de espera agotado"},
    },
)
def analizar_solicitud_endpoint(
    id_solicitud: UUID,
    respuesta: Response,
    clave: Annotated[UUID, Header(alias="Idempotency-Key")],
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> ListadoPropuestas:
    _solicitud_visible(db, contexto.user.id, id_solicitud)
    if not analizar_solicitud(db, id_solicitud, contexto.user.id, clave):
        respuesta.status_code = 200
    return _listado_propuestas(db, id_solicitud)


@router.patch(
    "/api/propuestas/{id_propuesta}",
    response_model=PropuestaOut,
    responses={401: {"description": "Sesión requerida o inválida"}, 403: {"description": "Rol no permitido"}, 404: {"description": "Propuesta inexistente o no accesible"}, 409: {"description": "Propuesta decidida o conflicto de edición"}, 422: {"description": "Entrada inválida"}},
)
def editar_propuesta_endpoint(
    id_propuesta: UUID,
    edicion: PropuestaEditar,
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> PropuestaOut:
    _propuesta_visible(db, contexto.user.id, id_propuesta)
    propuesta = editar_propuesta(db, id_propuesta, contexto.user.id, edicion)
    estado = db.scalar(select(Estado.nombre).where(Estado.id == propuesta.id_estado))
    if estado is None:
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.")
    return PropuestaOut(
        id=propuesta.id,
        idSolicitudInicial=propuesta.id_solicitud_inicial,
        titulo=propuesta.titulo,
        tipo=propuesta.tipo,
        descripcion=propuesta.descripcion,
        preguntasSugeridas=propuesta.preguntas_sugeridas,
        fechaAnalisis=propuesta.fecha_analisis,
        estado=estado,
        version=propuesta.version,
    )


@router.post(
    "/api/propuestas/{id_propuesta}/confirmar",
    response_model=IncidenciaOut,
    status_code=201,
    responses={200: {"model": IncidenciaOut, "description": "Incidencia existente por reintento"}, 401: {"description": "Sesión requerida o inválida"}, 403: {"description": "Rol no permitido"}, 404: {"description": "Propuesta inexistente o no accesible"}, 409: {"description": "Propuesta decidida, conflicto de versión o clave reutilizada"}, 422: {"description": "Entrada inválida"}},
)
def confirmar_propuesta_endpoint(
    id_propuesta: UUID,
    decision: DecisionPropuesta,
    respuesta: Response,
    clave: Annotated[UUID, Header(alias="Idempotency-Key")],
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> IncidenciaOut:
    _propuesta_visible(db, contexto.user.id, id_propuesta)
    incidencia, creada = confirmar_propuesta(
        db, id_propuesta, contexto.user.id, decision.version, clave
    )
    if not creada:
        respuesta.status_code = 200
    return _incidencia_out(db, incidencia)


@router.post(
    "/api/propuestas/{id_propuesta}/descartar",
    status_code=204,
    responses={401: {"description": "Sesión requerida o inválida"}, 403: {"description": "Rol no permitido"}, 404: {"description": "Propuesta inexistente o no accesible"}, 409: {"description": "Propuesta decidida, conflicto de versión o clave reutilizada"}, 422: {"description": "Entrada inválida"}},
)
def descartar_propuesta_endpoint(
    id_propuesta: UUID,
    decision: DecisionPropuesta,
    clave: Annotated[UUID, Header(alias="Idempotency-Key")],
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    _propuesta_visible(db, contexto.user.id, id_propuesta)
    descartar_propuesta(db, id_propuesta, contexto.user.id, decision.version, clave)
    return Response(status_code=204)


@router.get(
    "/api/solicitudes/{id_solicitud}/incidencias",
    response_model=list[IncidenciaOut],
    responses={401: {"description": "Sesión requerida o inválida"}, 403: {"description": "Rol no permitido"}, 404: {"description": "Solicitud inexistente o no accesible"}},
)
def listar_incidencias(
    id_solicitud: UUID,
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> list[IncidenciaOut]:
    _solicitud_visible(db, contexto.user.id, id_solicitud)
    filas = db.execute(
        select(Incidencia, Estado.nombre)
        .join(Estado, Estado.id == Incidencia.id_estado)
        .where(Incidencia.id_solicitud_inicial == id_solicitud)
        .order_by(Incidencia.fecha_registro, Incidencia.id)
    )
    return [_incidencia_out(db, incidencia, estado) for incidencia, estado in filas]


@router.post(
    "/api/solicitudes/{id_solicitud}/incidencias",
    response_model=IncidenciaOut,
    status_code=201,
    responses={200: {"model": IncidenciaOut, "description": "Incidencia existente por reintento"}, 401: {"description": "Sesión requerida o inválida"}, 403: {"description": "Rol no permitido"}, 404: {"description": "Solicitud inexistente o no accesible"}, 409: {"description": "Revisión finalizada, propuestas pendientes o clave reutilizada"}, 422: {"description": "Entrada inválida"}},
)
def registrar_incidencia_manual_endpoint(
    id_solicitud: UUID,
    alta: IncidenciaManual,
    respuesta: Response,
    clave: Annotated[UUID, Header(alias="Idempotency-Key")],
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> IncidenciaOut:
    _solicitud_visible(db, contexto.user.id, id_solicitud)
    incidencia, creada = registrar_incidencia_manual(
        db, id_solicitud, contexto.user.id, clave, alta
    )
    if not creada:
        respuesta.status_code = 200
    return _incidencia_out(db, incidencia)


@router.get(
    "/api/solicitudes/{id_solicitud}/aclaraciones",
    response_model=list[AclaracionOut],
    responses={401: {"description": "Sesión requerida o inválida"}, 403: {"description": "Rol no permitido"}, 404: {"description": "Solicitud inexistente o no accesible"}},
)
def listar_aclaraciones(
    id_solicitud: UUID,
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> list[AclaracionOut]:
    _solicitud_visible(db, contexto.user.id, id_solicitud)
    filas = db.scalars(
        select(Aclaracion)
        .where(Aclaracion.id_solicitud_inicial == id_solicitud)
        .order_by(Aclaracion.fecha_registro, Aclaracion.id)
    ).all()
    return [
        AclaracionOut(
            id=fila.id,
            idSolicitudInicial=fila.id_solicitud_inicial,
            idUsuario=fila.id_usuario,
            texto=fila.texto,
            fechaRegistro=fila.fecha_registro,
        )
        for fila in filas
    ]


@router.post(
    "/api/solicitudes/{id_solicitud}/aclaraciones",
    response_model=AclaracionOut,
    status_code=201,
    responses={401: {"description": "Sesión requerida o inválida"}, 403: {"description": "Rol no permitido"}, 404: {"description": "Solicitud inexistente o no accesible"}, 422: {"description": "Entrada inválida"}},
)
def agregar_aclaracion_endpoint(
    id_solicitud: UUID,
    alta: AclaracionAlta,
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> AclaracionOut:
    _solicitud_visible(db, contexto.user.id, id_solicitud)
    aclaracion = agregar_aclaracion(db, id_solicitud, contexto.user.id, alta)
    return AclaracionOut(
        id=aclaracion.id,
        idSolicitudInicial=aclaracion.id_solicitud_inicial,
        idUsuario=aclaracion.id_usuario,
        texto=aclaracion.texto,
        fechaRegistro=aclaracion.fecha_registro,
    )
