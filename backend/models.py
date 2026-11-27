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
    Integer, JSON, Numeric, SmallInteger, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base

ROLES = ("usuario", "administrador")                     # RNF-08
ESTADOS_CUENTA = ("pendiente", "aprobada", "rechazada")  # aprobación de cuentas por un administrador
FRUTOS = ("jitomate", "aguacate")                        # RF-09
NIVELES = ("sano", "leve", "moderado", "severo")         # RF-12


def _lista_sql(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint(f"rol IN ({_lista_sql(ROLES)})", name="ck_usuarios_rol"),
        CheckConstraint(f"estado IN ({_lista_sql(ESTADOS_CUENTA)})", name="ck_usuarios_estado"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100))
    correo: Mapped[str] = mapped_column(String(254))
    celular: Mapped[str | None] = mapped_column(String(30))
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64))
    telegram_link_hash: Mapped[str | None] = mapped_column(String(64))
    telegram_link_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    telegram_verificado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    contrasena_hash: Mapped[str] = mapped_column(String(255))   # bcrypt o Argon2 (RNF-06)
    rol: Mapped[str] = mapped_column(String(20), server_default="usuario")
    activo: Mapped[bool] = mapped_column(Boolean, server_default="true")
    # Las cuentas anteriores a la aprobación quedan "aprobada" por el valor por defecto de la columna
    estado: Mapped[str] = mapped_column(String(12), server_default="aprobada")
    # Fecha en que un administrador aprobó o rechazó la solicitud (vacía en cuentas anteriores a CC-041)
    estado_actualizado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Baja lógica: al eliminar la cuenta se desactiva (activo = false) y se guarda la fecha.
    # El registro y sus análisis se conservan.
    eliminado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Bloqueo temporal tras 5 intentos fallidos consecutivos de inicio de sesión (RNF-12)
    intentos_fallidos: Mapped[int] = mapped_column(Integer, server_default="0")
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Al restablecer la contraseña, los tokens JWT emitidos antes dejan de valer (RF-03)
    contrasena_actualizada: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Se llena cuando la persona confirma que el correo es suyo (enlace del correo de verificación)
    correo_verificado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    celular_verificado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def verificado(self) -> bool:
        return self.correo_verificado_en is not None

    @property
    def celular_verificado(self) -> bool:
        return self.celular_verificado_en is not None

    analisis: Mapped[list["Analisis"]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan", passive_deletes=True
    )


# El correo es único sin distinguir mayúsculas: "Ana@x.com" y "ana@x.com" son el mismo.
Index("ux_usuarios_correo_lower", func.lower(Usuario.correo), unique=True)
Index(
    "ux_usuarios_celular_verificado",
    Usuario.celular,
    unique=True,
    postgresql_where=text("celular_verificado_en IS NOT NULL"),
    sqlite_where=text("celular_verificado_en IS NOT NULL"),
)
Index(
    "ux_usuarios_telegram_chat_id",
    Usuario.telegram_chat_id,
    unique=True,
    postgresql_where=text("telegram_chat_id IS NOT NULL"),
    sqlite_where=text("telegram_chat_id IS NOT NULL"),
)


class Tratamiento(Base):
    __tablename__ = "tratamientos"

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100))
    analisis: Mapped[list["Analisis"]] = relationship(back_populates="tratamiento")


Index("ux_tratamientos_nombre_lower", func.lower(Tratamiento.nombre), unique=True)


class Analisis(Base):
    __tablename__ = "analisis"
    __table_args__ = (
        CheckConstraint(f"tipo_fruto IN ({_lista_sql(FRUTOS)})", name="ck_analisis_tipo_fruto"),
        CheckConstraint(f"nivel IN ({_lista_sql(NIVELES)})", name="ck_analisis_nivel"),
        CheckConstraint("porcentaje_danio BETWEEN 0 AND 100", name="ck_analisis_porcentaje"),
        CheckConstraint(
            "temperatura_c IS NULL OR temperatura_c >= -273.15",
            name="ck_analisis_temperatura_c",
        ),
        CheckConstraint(
            "dias_almacenamiento IS NULL OR dias_almacenamiento >= 0",
            name="ck_analisis_dias_almacenamiento",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE")
    )
    tratamiento_id: Mapped[int | None] = mapped_column(
        ForeignKey("tratamientos.id", ondelete="RESTRICT")
    )
    temperatura_c: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    dias_almacenamiento: Mapped[int | None] = mapped_column(Integer)
    tipo_fruto: Mapped[str] = mapped_column(String(20))
    porcentaje_danio: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    nivel: Mapped[str] = mapped_column(String(20))
    # Quedan vacías hasta que se conecte el almacenamiento privado de imágenes (RNF-10)
    url_imagen_original: Mapped[str | None] = mapped_column(Text)
    url_imagen_resultado: Mapped[str | None] = mapped_column(Text)
    nota: Mapped[str | None] = mapped_column(String(500))       # RF-16, opcional
    # Identificador que el investigador le pone a la muestra (el id es interno y no se muestra)
    etiqueta: Mapped[str | None] = mapped_column(String(60))
    # Detalles del tratamiento aplicado: cantidades, porciones, tiempos…
    comentario_tratamiento: Mapped[str | None] = mapped_column(String(1000))
    # Resultados obtenidos tras aplicar el tratamiento; se registran después, desde el detalle
    resultados: Mapped[str | None] = mapped_column(String(5000))
    resultados_actualizado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="analisis")
    tratamiento: Mapped["Tratamiento | None"] = relationship(back_populates="analisis")
    detalle: Mapped["AnalisisDetalle | None"] = relationship(
        back_populates="analisis", cascade="all, delete-orphan", uselist=False
    )
    vistas: Mapped[list["AnalisisVista"]] = relationship(
        back_populates="analisis", cascade="all, delete-orphan"
    )


# Historial paginado por usuario, del más reciente al más antiguo (RF-17, RNF-03)
Index("ix_analisis_usuario_fecha", Analisis.usuario_id, Analisis.fecha.desc())


class AnalisisDetalle(Base):
    __tablename__ = "analisis_detalles"
    __table_args__ = (
        CheckConstraint(
            "tipo_tejido IN ('exterior', 'cascara', 'pulpa')",
            name="ck_analisis_detalles_tipo_tejido",
        ),
        CheckConstraint("grado BETWEEN 0 AND 5", name="ck_analisis_detalles_grado"),
        CheckConstraint("area_total_px > 0", name="ck_analisis_detalles_area_total"),
        CheckConstraint(
            "area_danio_px BETWEEN 0 AND area_total_px",
            name="ck_analisis_detalles_area_danio",
        ),
        CheckConstraint(
            "metodo IN ('opencv', 'yolo-seg')",
            name="ck_analisis_detalles_metodo",
        ),
    )

    analisis_id: Mapped[int] = mapped_column(
        ForeignKey("analisis.id", ondelete="CASCADE"), primary_key=True
    )
    tipo_tejido: Mapped[str] = mapped_column(String(20))
    grado: Mapped[int] = mapped_column(SmallInteger)
    area_total_px: Mapped[int] = mapped_column(Integer)
    area_danio_px: Mapped[int] = mapped_column(Integer)
    area_total_cm2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    area_danio_cm2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    tamano_ancho_cm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    tamano_alto_cm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    calibracion_disponible: Mapped[bool] = mapped_column(Boolean)
    calibracion_cm: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    calibracion_px: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    metodo: Mapped[str] = mapped_column(String(20))
    posible_duplicado: Mapped[bool] = mapped_column(Boolean, server_default="false")
    vistas_contadas: Mapped[list[int]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    analisis: Mapped["Analisis"] = relationship(back_populates="detalle")


class AnalisisVista(Base):
    __tablename__ = "analisis_vistas"
    __table_args__ = (
        UniqueConstraint("analisis_id", "orden", name="ux_analisis_vistas_orden"),
        CheckConstraint("orden BETWEEN 0 AND 1", name="ck_analisis_vistas_orden"),
        CheckConstraint("area_total_px > 0", name="ck_analisis_vistas_area_total"),
        CheckConstraint(
            "area_danio_px BETWEEN 0 AND area_total_px",
            name="ck_analisis_vistas_area_danio",
        ),
        CheckConstraint("ancho_px > 0", name="ck_analisis_vistas_ancho"),
        CheckConstraint("alto_px > 0", name="ck_analisis_vistas_alto"),
        CheckConstraint(
            "ancho_fruto_px BETWEEN 1 AND ancho_px",
            name="ck_analisis_vistas_ancho_fruto",
        ),
        CheckConstraint(
            "alto_fruto_px BETWEEN 1 AND alto_px",
            name="ck_analisis_vistas_alto_fruto",
        ),
        CheckConstraint("escala_imagen > 0", name="ck_analisis_vistas_escala"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    analisis_id: Mapped[int] = mapped_column(
        ForeignKey("analisis.id", ondelete="CASCADE")
    )
    orden: Mapped[int] = mapped_column(SmallInteger)
    contada: Mapped[bool] = mapped_column(Boolean)
    original_path: Mapped[str] = mapped_column(Text)
    resaltada_path: Mapped[str] = mapped_column(Text)
    mascara_fruto_path: Mapped[str] = mapped_column(Text)
    mascara_danio_path: Mapped[str] = mapped_column(Text)
    area_total_px: Mapped[int] = mapped_column(Integer)
    area_danio_px: Mapped[int] = mapped_column(Integer)
    ancho_px: Mapped[int] = mapped_column(Integer)
    alto_px: Mapped[int] = mapped_column(Integer)
    ancho_fruto_px: Mapped[int] = mapped_column(Integer)
    alto_fruto_px: Mapped[int] = mapped_column(Integer)
    escala_imagen: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    analisis: Mapped["Analisis"] = relationship(back_populates="vistas")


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


class VerificacionCelular(Base):
    """Reto OTP de un solo uso enviado por Telegram."""
    __tablename__ = "verificaciones_celular"

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), index=True
    )
    twilio_sid: Mapped[str | None] = mapped_column(String(34), index=True, nullable=True)
    codigo_hash: Mapped[str | None] = mapped_column(String(96), nullable=True)
    intentos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    celular: Mapped[str] = mapped_column(String(16))
    canal: Mapped[str] = mapped_column(String(10))
    proposito: Mapped[str] = mapped_column(String(30))
    fecha_creacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    usado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VerificacionTelegram(Base):
    """Código OTP de un solo uso para verificar Telegram, iniciar sesión o recuperar acceso."""
    __tablename__ = "verificaciones_telegram"

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), index=True
    )
    codigo_hash: Mapped[str] = mapped_column(String(96))
    intentos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    proposito: Mapped[str] = mapped_column(String(40))
    fecha_creacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    usado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


Index(
    "ix_verificaciones_telegram_usuario_proposito_fecha",
    VerificacionTelegram.usuario_id,
    VerificacionTelegram.proposito,
    VerificacionTelegram.fecha_creacion,
)
