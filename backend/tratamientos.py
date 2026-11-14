"""Catálogo compartido de tratamientos de almacenamiento.

Es el mismo para todos los usuarios. Un tratamiento usado en algún análisis no se puede
eliminar (la llave foránea es ON DELETE RESTRICT); sí se puede renombrar, y el nuevo nombre
se ve en todos los análisis que lo usan."""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import Analisis, Tratamiento, Usuario
from schemas import TratamientoEntrada
from seguridad import get_usuario_actual

log = logging.getLogger("escala.tratamientos")
router = APIRouter(prefix="/api/tratamientos", tags=["Tratamientos"])


@router.get("", summary="Listar tratamientos")
def listar_tratamientos(
    _: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    filas = db.execute(
        select(Tratamiento, func.count(Analisis.id))
        .outerjoin(Analisis, Analisis.tratamiento_id == Tratamiento.id)
        .group_by(Tratamiento.id)
        .order_by(func.lower(Tratamiento.nombre), Tratamiento.id)
    ).all()
    # usos = análisis de todos los usuarios que lo tienen; decide si se puede eliminar
    return [{"id": t.id, "nombre": t.nombre, "usos": usos} for t, usos in filas]


def _usos(db: Session, tratamiento_id: int) -> int:
    return db.scalar(select(func.count(Analisis.id)).where(Analisis.tratamiento_id == tratamiento_id)) or 0


def _nombre_repetido(db: Session, nombre: str, excepto: int | None = None) -> bool:
    consulta = select(Tratamiento.id).where(func.lower(Tratamiento.nombre) == nombre.lower())
    if excepto is not None:
        consulta = consulta.where(Tratamiento.id != excepto)
    return db.scalar(consulta) is not None


@router.post("", status_code=status.HTTP_201_CREATED, summary="Agregar un tratamiento")
def crear_tratamiento(
    entrada: TratamientoEntrada,
    _: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    nombre = entrada.nombre
    if _nombre_repetido(db, nombre):
        raise HTTPException(409, "Ya existe un tratamiento con ese nombre.")

    tratamiento = Tratamiento(nombre=nombre)
    db.add(tratamiento)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        log.info("No se pudo crear el tratamiento porque el nombre ya existe.")
        raise HTTPException(409, "Ya existe un tratamiento con ese nombre.")
    db.refresh(tratamiento)
    return {"id": tratamiento.id, "nombre": tratamiento.nombre, "usos": 0}


@router.patch("/{tratamiento_id}", summary="Corregir el nombre de un tratamiento")
def editar_tratamiento(
    tratamiento_id: int,
    entrada: TratamientoEntrada,
    _: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    tratamiento = db.get(Tratamiento, tratamiento_id)
    if tratamiento is None:
        raise HTTPException(404, "El tratamiento no existe.")
    if _nombre_repetido(db, entrada.nombre, excepto=tratamiento.id):
        raise HTTPException(409, "Ya existe un tratamiento con ese nombre.")
    tratamiento.nombre = entrada.nombre
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Ya existe un tratamiento con ese nombre.")
    return {"id": tratamiento.id, "nombre": tratamiento.nombre, "usos": _usos(db, tratamiento.id)}


@router.delete("/{tratamiento_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Eliminar un tratamiento sin usar")
def eliminar_tratamiento(
    tratamiento_id: int,
    _: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    tratamiento = db.get(Tratamiento, tratamiento_id)
    if tratamiento is None:
        raise HTTPException(404, "El tratamiento no existe.")
    usos = _usos(db, tratamiento.id)
    if usos:
        raise HTTPException(
            409,
            f"No se puede eliminar: se usa en {usos} análisis. Si el nombre está mal, edítalo.",
        )
    db.delete(tratamiento)
    try:
        db.commit()
    except IntegrityError:   # otro usuario lo usó entre la revisión y el borrado
        db.rollback()
        raise HTTPException(409, "No se puede eliminar: el tratamiento acaba de usarse en un análisis.")
