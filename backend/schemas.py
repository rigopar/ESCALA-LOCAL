"""Esquemas de entrada y salida de la API (Pydantic).

Los modelos de SQLAlchemy (models.py) nunca se devuelven directamente: las
respuestas usan estos esquemas para que la contraseña y su hash no salgan nunca.
"""
import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_BYTES_CONTRASENA = 72   # límite de bcrypt

Nombre = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Correo = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254)]
CelularE164 = Annotated[str, StringConstraints(pattern=r"^\+[1-9]\d{7,14}$")]


def validar_correo(correo: str) -> str:
    if not PATRON_CORREO.match(correo):
        raise ValueError("No es un correo electrónico válido")
    return correo


def normalizar_celular(celular: object) -> object:
    if isinstance(celular, str):
        return re.sub(r"[\s().-]", "", celular)
    return celular


def validar_contrasena_nueva(contrasena: str) -> str:
    """Reglas para una contraseña nueva (registro y restablecimiento)."""
    # Con acentos o ñ un carácter ocupa más de un byte
    if len(contrasena.encode("utf-8")) > MAX_BYTES_CONTRASENA:
        raise ValueError("La contraseña es demasiado larga")
    # Misma regla que muestra la pantalla de registro
    if (
        not any(c.isupper() for c in contrasena)
        or not any(c.islower() for c in contrasena)
        or not any(c.isdigit() for c in contrasena)
    ):
        raise ValueError("La contraseña debe tener mayúscula, minúscula y número")
    return contrasena


ContrasenaNueva = Annotated[str, Field(min_length=8, max_length=72, examples=["Jitomate2026"])]


class NuevoUsuarioEntrada(BaseModel):
    """Cuenta que da de alta el administrador; puede iniciar sesión de inmediato."""
    nombre: Nombre = Field(examples=["Ana López"])
    correo: Correo = Field(examples=["ana@ejemplo.com"])
    contrasena: ContrasenaNueva
    rol: Literal["usuario", "administrador"] = "usuario"

    _correo = field_validator("correo")(validar_correo)
    _contrasena = field_validator("contrasena")(validar_contrasena_nueva)


class ContrasenaAdminEntrada(BaseModel):
    contrasena: ContrasenaNueva

    _contrasena = field_validator("contrasena")(validar_contrasena_nueva)


class ActivoEntrada(BaseModel):
    activo: bool


class TratamientoEntrada(BaseModel):
    nombre: Nombre


class RecuperarEntrada(BaseModel):
    correo: Correo = Field(examples=["ana@ejemplo.com"])

    _correo = field_validator("correo")(validar_correo)


class RestablecerEntrada(BaseModel):
    token: str = Field(min_length=20, max_length=200, description="El token del enlace que llegó por correo")
    contrasena: ContrasenaNueva

    _contrasena = field_validator("contrasena")(validar_contrasena_nueva)


class VerificarEntrada(BaseModel):
    token: str = Field(min_length=20, max_length=2000, description="El token del enlace del correo de verificación")


class Mensaje(BaseModel):
    detail: str


class LoginEntrada(BaseModel):
    correo: Correo = Field(examples=["ana@ejemplo.com"])
    contrasena: str = Field(min_length=1, max_length=200, examples=["Jitomate2026"])


class UsuarioPublico(BaseModel):
    """Datos del usuario que sí se pueden devolver (sin contraseña ni hash)."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    correo: str
    celular: str | None = None
    celular_verificado: bool = Field(description="Si la titularidad del número celular fue verificada")
    rol: str
    activo: bool
    fecha_registro: datetime
    verificado: bool = Field(description="Si ya confirmó su correo con el enlace que se le envió")
    estado: str = Field(default="aprobada", description="pendiente, aprobada o rechazada")


class TokenSalida(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expira_en: int = Field(description="Segundos de vida del token")
    usuario: UsuarioPublico


class Error(BaseModel):
    """Forma de todas las respuestas de error (se documenta en /docs)."""
    detail: str


# --- Perfil -------------------------------------------------------------------

ContrasenaActual = Annotated[str, Field(min_length=1, max_length=200, description="Contraseña actual, para confirmar que es la persona dueña de la cuenta")]


class PerfilEntrada(BaseModel):
    nombre: Nombre = Field(examples=["Ana López"])


class CanalCelularEntrada(BaseModel):
    canal: Literal["telegram"] = "telegram"


class TelegramVinculoSalida(BaseModel):
    detail: str
    url: str
    expira_en: int


class TelegramEstadoSalida(BaseModel):
    vinculado: bool
    verificado: bool


class ConfirmarVerificacionTelegramEntrada(BaseModel):
    challenge_id: int = Field(gt=0)
    codigo: str = Field(pattern=r"^\d{6}$")


class CodigoTelegramEntrada(RecuperarEntrada):
    codigo: str = Field(pattern=r"^\d{6}$")


class RestablecerTelegramEntrada(CodigoTelegramEntrada):
    contrasena: ContrasenaNueva

    _contrasena = field_validator("contrasena")(validar_contrasena_nueva)


class CodigoTelegramSalida(BaseModel):
    detail: str
    challenge_id: int


class EnviarVerificacionCelularEntrada(CanalCelularEntrada):
    celular: CelularE164 = Field(examples=["+523111234567"])

    _celular = field_validator("celular", mode="before")(normalizar_celular)


class ConfirmarVerificacionCelularEntrada(BaseModel):
    challenge_id: int = Field(gt=0)
    codigo: str = Field(pattern=r"^\d{6}$")


class RecuperarCelularEntrada(CanalCelularEntrada):
    celular: CelularE164 = Field(examples=["+523111234567"])

    _celular = field_validator("celular", mode="before")(normalizar_celular)


class RestablecerCelularEntrada(BaseModel):
    celular: CelularE164 = Field(examples=["+523111234567"])
    codigo: str = Field(pattern=r"^\d{6}$")
    contrasena: ContrasenaNueva

    _celular = field_validator("celular", mode="before")(normalizar_celular)
    _contrasena = field_validator("contrasena")(validar_contrasena_nueva)


class CodigoCelularSalida(BaseModel):
    detail: str
    challenge_id: int


class CambioCorreoEntrada(BaseModel):
    correo: Correo = Field(examples=["ana.nuevo@ejemplo.com"])
    contrasena: ContrasenaActual

    _correo = field_validator("correo")(validar_correo)


class CambioContrasenaEntrada(BaseModel):
    actual: ContrasenaActual
    nueva: ContrasenaNueva

    _nueva = field_validator("nueva")(validar_contrasena_nueva)


class EliminarCuentaEntrada(BaseModel):
    contrasena: ContrasenaActual
    conservar_analisis: bool = Field(
        default=True,
        description="Obsoleto desde CC-041: la baja es lógica y los análisis siempre se conservan; se ignora",
    )


class CambioCorreoSalida(BaseModel):
    detail: str
    usuario: UsuarioPublico
    requiere_verificacion: bool = Field(description="Si el correo nuevo debe confirmarse con el enlace enviado antes del próximo inicio de sesión")


class FotoPerfil(BaseModel):
    url: str | None = Field(description="Enlace firmado temporal de la foto, o null si no tiene")


class SolicitudSalida(BaseModel):
    """Una cuenta que espera (o recibió) la decisión de un administrador."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    correo: str
    estado: str
    rol: str = "usuario"
    verificado: bool
    fecha_registro: datetime
    estado_actualizado_en: datetime | None = Field(
        default=None,
        description="Cuándo se aprobó o rechazó; null si está pendiente o si se decidió antes de que se registrara esta fecha",
    )


class AnalisisArchivo(BaseModel):
    id: int
    fecha: datetime
    fruto: str
    nivel: str = Field(description="Dato interno heredado; la escala oficial es el grado")
    grado: int | None = None
    cuenta_eliminada: bool = Field(default=False, description="Si el análisis es de una cuenta dada de baja")
    tipo_tejido: str | None = None
    porcentaje: float
    tratamiento: str | None = None
    etiqueta: str | None = None
    temperatura_c: float | None = None
    dias_almacenamiento: int | None = None


class ArchivoSalida(BaseModel):
    total: int
    pagina: int
    elementos: list[AnalisisArchivo]


class ResumenAdmin(BaseModel):
    pendientes: int = Field(description="Solicitudes de cuenta que esperan decisión")


class TelegramConfig(BaseModel):
    habilitado: bool = Field(description="Si el servidor tiene Telegram configurado (bot y webhook)")
