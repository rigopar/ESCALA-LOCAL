"""Modelos de la base de datos (diagrama ER en docs/diagrama_er.png).

Tablas:
  usuarios  -> RF-01, RF-02, RF-25 y RNF-06 / RNF-08
  analisis  -> RF-15 a RF-20 y RNF-09
  tokens_recuperacion -> RF-03 (restablecer contraseña)

El mismo esquema, en SQL, está en schema.sql (para pegarlo en Supabase).
Si cambia uno, cambie el otro.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, Identity, Index,
    Integer, Numeric, String, Text, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base

ROLES = ("usuario", "administrador")                     # RNF-08
FRUTOS = ("jitomate", "aguacate")                        # RF-09
NIVELES = ("sano", "leve", "moderado", "severo")         # RF-12


def _lista_sql(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint(f"rol IN ({_lista_sql(ROLES)})", name="ck_usuarios_rol"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100))
    correo: Mapped[str] = mapped_column(String(254))
    contrasena_hash: Mapped[str] = mapped_column(String(255))   # bcrypt o Argon2 (RNF-06)
    rol: Mapped[str] = mapped_column(String(20), server_default="usuario")
    activo: Mapped[bool] = mapped_column(Boolean, server_default="true")
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Bloqueo temporal tras 5 intentos fallidos consecutivos de inicio de sesión (RNF-12)
    intentos_fallidos: Mapped[int] = mapped_column(Integer, server_default="0")
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Al restablecer la contraseña, los tokens JWT emitidos antes dejan de valer (RF-03)
    contrasena_actualizada: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    analisis: Mapped[list["Analisis"]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan", passive_deletes=True
    )


# El correo es único sin distinguir mayúsculas: "Ana@x.com" y "ana@x.com" son el mismo.
Index("ux_usuarios_correo_lower", func.lower(Usuario.correo), unique=True)


class Analisis(Base):
    __tablename__ = "analisis"
    __table_args__ = (
        CheckConstraint(f"tipo_fruto IN ({_lista_sql(FRUTOS)})", name="ck_analisis_tipo_fruto"),
        CheckConstraint(f"nivel IN ({_lista_sql(NIVELES)})", name="ck_analisis_nivel"),
        CheckConstraint("porcentaje_danio BETWEEN 0 AND 100", name="ck_analisis_porcentaje"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE")
    )
    tipo_fruto: Mapped[str] = mapped_column(String(20))
    porcentaje_danio: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    nivel: Mapped[str] = mapped_column(String(20))
    # Quedan vacías hasta que se conecte el almacenamiento privado de imágenes (RNF-10)
    url_imagen_original: Mapped[str | None] = mapped_column(Text)
    url_imagen_resultado: Mapped[str | None] = mapped_column(Text)
    nota: Mapped[str | None] = mapped_column(String(500))       # RF-16, opcional
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="analisis")


# Historial paginado por usuario, del más reciente al más antiguo (RF-17, RNF-03)
Index("ix_analisis_usuario_fecha", Analisis.usuario_id, Analisis.fecha.desc())


class TokenRecuperacion(Base):
    """Enlace de un solo uso para restablecer la contraseña (RF-03).

    Solo se guarda el hash SHA-256 del token: quien lea la base de datos no puede
    usar los enlaces que viajan por correo.
    """
    __tablename__ = "tokens_recuperacion"

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expira_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fecha_creacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
