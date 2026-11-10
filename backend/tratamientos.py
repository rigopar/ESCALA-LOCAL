"""Catálogo compartido de tratamientos de almacenamiento."""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import Tratamiento, Usuario
from schemas import TratamientoEntrada
from seguridad import get_usuario_actual

log = logging.getLogger("escala.tratamientos")
router = APIRouter(prefix="/api/tratamientos", tags=["Tratamientos"])


@router.get("", summary="Listar tratamientos")
def listar_tratamientos(
    _: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    tratamientos = db.scalars(
        select(Tratamiento).order_by(func.lower(Tratamiento.nombre), Tratamiento.id)
    ).all()
    return [{"id": tratamiento.id, "nombre": tratamiento.nombre} for tratamiento in tratamientos]


@router.post("", status_code=status.HTTP_201_CREATED, summary="Agregar un tratamiento")
def crear_tratamiento(
    entrada: TratamientoEntrada,
    _: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    nombre = entrada.nombre
    existente = db.scalar(
        select(Tratamiento.id).where(func.lower(Tratamiento.nombre) == nombre.lower())
    )
    if existente is not None:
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
    return {"id": tratamiento.id, "nombre": tratamiento.nombre}
