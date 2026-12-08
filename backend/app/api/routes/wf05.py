from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.api.routes.projects import authorized_projects_statement
from app.api.routes.solicitudes import require_analista
from app.auth.dependencies import AuthContext
from app.core.errors import APIError
from app.db.session import get_db
from app.models.auth import Proyecto, Usuario
from app.models.solicitudes import Estado, Historial, SolicitudInicial
from app.models.wf04 import Incidencia
from app.models.wf05 import Resolucion, TipoTrabajo
from app.schemas.solicitudes import SolicitudNumerada
from app.schemas.wf05 import (
    ActorOut,
    CambiarEstadoIncidencia,
    HistorialIncidenciaOut,
    IncidenciaDetalleOut,
    IncidenciaResumenOut,
    IncidenciasListadoOut,
    ProyectoOut,
    ResolucionAlta,
    ResolucionOut,
    TipoTrabajoOut,
)
from app.services.wf05 import cambiar_a_en_curso, registrar_resolucion


router = APIRouter(tags=["incidencias"])

EstadoAnterior = aliased(Estado)
EstadoNuevo = aliased(Estado)


def _proyectos_analista(id_usuario: UUID):
    return authorized_projects_statement(
        id_usuario, required_role="Analista"
    ).with_only_columns(Proyecto.id).correlate(None)


def _incidencias_visibles(id_usuario: UUID):
    return (
        select(Incidencia, Estado.nombre, Proyecto, SolicitudInicial, Usuario)
        .join(
            SolicitudInicial,
            SolicitudInicial.id == Incidencia.id_solicitud_inicial,
        )
        .join(Proyecto, Proyecto.id == SolicitudInicial.id_proyecto)
        .join(Estado, Estado.id == Incidencia.id_estado)
        .outerjoin(Usuario, Usuario.id == Incidencia.id_responsable)
        .where(
            SolicitudInicial.id_proyecto.in_(_proyectos_analista(id_usuario)),
            Estado.categoria == "incidencia",
            Estado.activo.is_(True),
        )
    )


def _actor(usuario: Usuario | None) -> ActorOut | None:
    if usuario is None:
        return None
    return ActorOut(
        id=usuario.id,
        nombre=usuario.nombre,
        apellido=usuario.apellido,
    )


def _incidencia_resumen(fila) -> IncidenciaResumenOut:
    incidencia, estado, proyecto, solicitud, responsable = fila
    return IncidenciaResumenOut(
        id=incidencia.id,
        idSolicitudInicial=solicitud.id,
        idPropuesta=incidencia.id_propuesta,
        solicitud=SolicitudNumerada(id=solicitud.id, numero=solicitud.numero),
        proyecto=ProyectoOut(id=proyecto.id, nombre=proyecto.nombre),
        titulo=incidencia.titulo,
        tipo=incidencia.tipo,
        estado=estado,
        prioridad=incidencia.prioridad,
        idResponsable=incidencia.id_responsable,
        responsable=_actor(responsable),
        fechaRegistro=incidencia.fecha_registro,
    )


def _historial_out(db: Session, evento: Historial) -> HistorialIncidenciaOut:
    actor = db.get(Usuario, evento.id_usuario)
    anterior = (
        db.scalar(select(Estado.nombre).where(Estado.id == evento.id_estado_anterior))
        if evento.id_estado_anterior is not None
        else None
    )
    nuevo = (
        db.scalar(select(Estado.nombre).where(Estado.id == evento.id_estado_nuevo))
        if evento.id_estado_nuevo is not None
        else None
    )
    if actor is None:
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.")
    return HistorialIncidenciaOut(
        id=evento.id,
        actor=ActorOut(id=actor.id, nombre=actor.nombre, apellido=actor.apellido),
        fechaAccion=evento.fecha_accion,
        tipoAccion=evento.tipo_accion,
        estadoAnterior=anterior,
        estadoNuevo=nuevo,
    )


def _historial_incidencia(db: Session, id_incidencia: UUID) -> list[HistorialIncidenciaOut]:
    filas = db.execute(
        select(
            Historial,
            Usuario,
            EstadoAnterior.nombre,
            EstadoNuevo.nombre,
        )
        .join(Usuario, Usuario.id == Historial.id_usuario)
        .outerjoin(EstadoAnterior, EstadoAnterior.id == Historial.id_estado_anterior)
        .outerjoin(EstadoNuevo, EstadoNuevo.id == Historial.id_estado_nuevo)
        .where(Historial.id_incidencia == id_incidencia)
        .order_by(Historial.fecha_accion, Historial.id)
    ).all()
    return [
        HistorialIncidenciaOut(
            id=evento.id,
            actor=ActorOut(
                id=actor.id,
                nombre=actor.nombre,
                apellido=actor.apellido,
            ),
            fechaAccion=evento.fecha_accion,
            tipoAccion=evento.tipo_accion,
            estadoAnterior=estado_anterior,
            estadoNuevo=estado_nuevo,
        )
        for evento, actor, estado_anterior, estado_nuevo in filas
    ]


def _resolucion_out(db: Session, id_incidencia: UUID) -> ResolucionOut | None:
    fila = db.execute(
        select(Resolucion, TipoTrabajo, Usuario)
        .join(TipoTrabajo, TipoTrabajo.id == Resolucion.id_tipo_trabajo)
        .join(Usuario, Usuario.id == Resolucion.id_usuario)
        .where(Resolucion.id_incidencia == id_incidencia)
    ).one_or_none()
    if fila is None:
        return None
    resolucion, tipo_trabajo, actor = fila
    return ResolucionOut(
        id=resolucion.id,
        idIncidencia=resolucion.id_incidencia,
        idUsuario=resolucion.id_usuario,
        actor=ActorOut(
            id=actor.id,
            nombre=actor.nombre,
            apellido=actor.apellido,
        ),
        solucionAplicada=resolucion.descripcion,
        idTipoTrabajo=tipo_trabajo.id,
        tipoTrabajo=TipoTrabajoOut(
            id=tipo_trabajo.id,
            nombre=tipo_trabajo.nombre,
            descripcion=tipo_trabajo.descripcion,
        ),
        fechaResolucion=resolucion.fecha_resolucion,
    )


def _incidencia_visible(db: Session, id_usuario: UUID, id_incidencia: UUID):
    fila = db.execute(
        _incidencias_visibles(id_usuario).where(Incidencia.id == id_incidencia)
    ).one_or_none()
    if fila is None:
        raise APIError(
            404, "INCIDENCIA_NO_ENCONTRADA", "La incidencia no existe."
        )
    return fila


@router.get(
    "/api/tipos-trabajo",
    response_model=list[TipoTrabajoOut],
    responses={
        401: {"description": "Sesión requerida o inválida"},
        403: {"description": "Rol no permitido"},
    },
)
def listar_tipos_trabajo(
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> list[TipoTrabajoOut]:
    tipos = db.scalars(
        select(TipoTrabajo)
        .where(TipoTrabajo.activo.is_(True))
        .order_by(TipoTrabajo.nombre, TipoTrabajo.id)
    ).all()
    return [
        TipoTrabajoOut(id=tipo.id, nombre=tipo.nombre, descripcion=tipo.descripcion)
        for tipo in tipos
    ]


@router.get(
    "/api/incidencias",
    response_model=IncidenciasListadoOut,
    responses={
        401: {"description": "Sesión requerida o inválida"},
        403: {"description": "Rol no permitido"},
    },
)
def listar_incidencias(
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
    proyecto_id: Annotated[UUID | None, Query(alias="proyectoId")] = None,
    estado: Annotated[
        Literal["Registrada", "En curso", "Resuelta"] | None, Query()
    ] = None,
) -> IncidenciasListadoOut:
    consulta = _incidencias_visibles(contexto.user.id)
    if proyecto_id is not None:
        consulta = consulta.where(Proyecto.id == proyecto_id)
    if estado is not None:
        consulta = consulta.where(Estado.nombre == estado)
    filas = db.execute(
        consulta.order_by(Incidencia.fecha_registro.desc(), Incidencia.id.desc())
    ).all()
    return IncidenciasListadoOut(
        incidencias=[_incidencia_resumen(fila) for fila in filas]
    )


@router.get(
    "/api/incidencias/{id_incidencia}",
    response_model=IncidenciaDetalleOut,
    responses={
        401: {"description": "Sesión requerida o inválida"},
        403: {"description": "Rol no permitido"},
        404: {"description": "Incidencia inexistente o no accesible"},
    },
)
def obtener_incidencia(
    id_incidencia: UUID,
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> IncidenciaDetalleOut:
    fila = _incidencia_visible(db, contexto.user.id, id_incidencia)
    incidencia, _, _, _, _ = fila
    resumen = _incidencia_resumen(fila)
    datos_resumen = resumen.model_dump()
    datos_resumen["solicitud"] = resumen.solicitud
    return IncidenciaDetalleOut(
        **datos_resumen,
        descripcion=incidencia.descripcion,
        fechaUltMod=incidencia.fecha_ult_mod,
        resolucion=_resolucion_out(db, incidencia.id),
        historial=_historial_incidencia(db, incidencia.id),
    )


@router.patch(
    "/api/incidencias/{id_incidencia}/estado",
    response_model=HistorialIncidenciaOut,
    responses={
        401: {"description": "Sesión requerida o inválida"},
        403: {"description": "Rol no permitido u origen rechazado"},
        404: {"description": "Incidencia inexistente o no accesible"},
        409: {"description": "Transición o clave de idempotencia en conflicto"},
        422: {"description": "Entrada inválida"},
    },
)
def cambiar_estado_incidencia(
    id_incidencia: UUID,
    cambio: CambiarEstadoIncidencia,
    clave: Annotated[UUID, Header(alias="Idempotency-Key")],
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> HistorialIncidenciaOut:
    _incidencia_visible(db, contexto.user.id, id_incidencia)
    evento, _ = cambiar_a_en_curso(
        db, id_incidencia, contexto.user.id, clave
    )
    return _historial_out(db, evento)


@router.post(
    "/api/incidencias/{id_incidencia}/resolver",
    response_model=ResolucionOut,
    status_code=201,
    responses={
        200: {"model": ResolucionOut, "description": "Resultado existente por reintento"},
        401: {"description": "Sesión requerida o inválida"},
        403: {"description": "Rol no permitido u origen rechazado"},
        404: {"description": "Incidencia inexistente o no accesible"},
        409: {"description": "Transición o clave de idempotencia en conflicto"},
        422: {"description": "Entrada o tipo de trabajo inválido"},
    },
)
def resolver_incidencia(
    id_incidencia: UUID,
    alta: ResolucionAlta,
    respuesta: Response,
    clave: Annotated[UUID, Header(alias="Idempotency-Key")],
    contexto: Annotated[AuthContext, Depends(require_analista)],
    db: Annotated[Session, Depends(get_db)],
) -> ResolucionOut:
    _incidencia_visible(db, contexto.user.id, id_incidencia)
    resolucion, creada = registrar_resolucion(
        db,
        id_incidencia,
        contexto.user.id,
        clave,
        alta.solucionAplicada,
        alta.idTipoTrabajo,
    )
    if not creada:
        respuesta.status_code = 200
    resultado = _resolucion_out(db, id_incidencia)
    if resultado is None:
        raise APIError(500, "ERROR_INTERNO", "Ocurrió un error interno.")
    return resultado
