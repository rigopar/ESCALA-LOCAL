"""Endpoints de autenticación: registro, inicio de sesión, usuario actual y
recuperación de contraseña (RF-01, RF-02, RF-03)."""
import hashlib
import html as html_lib
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from correo import enviar_correo, smtp_configurado
from database import get_db
import google_login
from administracion import avisar_solicitud, requiere_aprobacion
from models import TokenRecuperacion, Usuario
from schemas import (
    Error, GoogleConfig, GoogleEntrada, LoginEntrada, Mensaje, RecuperarEntrada, RegistroEntrada, RestablecerEntrada,
    TokenSalida, UsuarioPublico, VerificarEntrada,
)
from seguridad import (
    HASH_FICTICIO, cifrar_contrasena, crear_token, crear_token_verificacion, get_usuario_actual,
    HORAS_VERIFICACION, leer_token_verificacion, minutos_expiracion, verificar_contrasena,
)

MAX_INTENTOS = 5           # intentos fallidos consecutivos antes del bloqueo (RNF-12)
MINUTOS_BLOQUEO = 15

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])

CORREO_REPETIDO = "Ya existe una cuenta con ese correo."
CUENTA_PENDIENTE = "Tu cuenta está pendiente de aprobación. Un administrador la revisará y te avisaremos por correo."
CUENTA_RECHAZADA = "Tu solicitud de cuenta no fue aprobada. Si crees que es un error, escribe al equipo de soporte."
SOLICITUD_ENVIADA = "Recibimos tu solicitud. Un administrador la revisará y te avisaremos por correo cuando puedas entrar."
CREDENCIALES_INCORRECTAS = "Correo o contraseña incorrectos."
CORREO_SIN_VERIFICAR = "Verifica tu correo para entrar. Revisa tu bandeja o solicita otro enlace."
RESPUESTA_REENVIAR = "Si hay una cuenta pendiente de verificar con ese correo, te enviamos un nuevo enlace."
ENLACE_VERIFICACION_INVALIDO = "El enlace de verificación no es válido o ya venció. Solicita uno nuevo."


def _correo_verificacion(usuario: Usuario, enlace: str) -> tuple[str, str, str]:
    asunto = "Confirma tu correo en Escala"
    texto = (
        f"Hola, {usuario.nombre}.\n\n"
        "Para terminar de crear tu cuenta de Escala, confirma que este correo es tuyo.\n"
        f"Abre este enlace (vence en {HORAS_VERIFICACION} horas):\n\n"
        f"{enlace}\n\n"
        "Si no creaste esta cuenta, ignora este correo: no se activará."
    )
    html = (
        f"<p>Hola, {html_lib.escape(usuario.nombre)}.</p>"
        "<p>Para terminar de crear tu cuenta de Escala, confirma que este correo es tuyo.</p>"
        f'<p><a href="{html_lib.escape(enlace)}">Confirmar mi correo</a></p>'
        f"<p>El enlace vence en {HORAS_VERIFICACION} horas.</p>"
        "<p>Si no creaste esta cuenta, ignora este correo: no se activará.</p>"
    )
    return asunto, texto, html


def _enviar_verificacion(tareas: BackgroundTasks, usuario: Usuario) -> None:
    enlace = f"{_url_frontend()}/?verificar={crear_token_verificacion(usuario)}"
    tareas.add_task(enviar_correo, usuario.correo, *_correo_verificacion(usuario, enlace))


def _url_frontend() -> str:
    return os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")


def _correo_bienvenida(usuario: Usuario) -> tuple[str, str, str]:
    enlace = _url_frontend()
    asunto = "Bienvenido a Escala"
    texto = (
        f"Hola, {usuario.nombre}.\n\n"
        "¡Bienvenido a Escala! Tu cuenta quedó registrada con este correo.\n"
        "Ya puedes iniciar sesión y analizar el daño superficial de tus jitomates y aguacates:\n\n"
        f"{enlace}\n\n"
        "Si no creaste esta cuenta, ignora este correo o usa \"¿Olvidaste tu contraseña?\" "
        "en la pantalla de inicio de sesión para tomar el control de ella."
    )
    html = (
        f"<p>Hola, {html_lib.escape(usuario.nombre)}.</p>"
        "<p><strong>¡Bienvenido a Escala!</strong> Tu cuenta quedó registrada con este correo.</p>"
        "<p>Ya puedes iniciar sesión y analizar el daño superficial de tus jitomates y aguacates.</p>"
        f'<p><a href="{html_lib.escape(enlace)}">Ir a Escala</a></p>'
        "<p>Si no creaste esta cuenta, ignora este correo o usa «¿Olvidaste tu contraseña?» "
        "en la pantalla de inicio de sesión para tomar el control de ella.</p>"
    )
    return asunto, texto, html


def _buscar_por_correo(db: Session, correo: str) -> Usuario | None:
    return db.scalar(select(Usuario).where(func.lower(Usuario.correo) == correo))


def _exigir_aprobada(usuario: Usuario) -> None:
    if usuario.estado == "pendiente":
        raise HTTPException(status.HTTP_403_FORBIDDEN, CUENTA_PENDIENTE)
    if usuario.estado == "rechazada":
        raise HTTPException(status.HTTP_403_FORBIDDEN, CUENTA_RECHAZADA)


def _bloqueado(minutos: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Demasiados intentos fallidos. Intente de nuevo en {minutos} minuto(s).",
        headers={"Retry-After": str(minutos * 60)},
    )


@router.post(
    "/registro",
    status_code=status.HTTP_201_CREATED,
    response_model=UsuarioPublico,
    summary="Crear una cuenta",
    responses={409: {"model": Error, "description": "Correo repetido"},
               422: {"model": Error, "description": "Datos inválidos"}},
)
def registro(datos: RegistroEntrada, tareas: BackgroundTasks, db: Session = Depends(get_db)):
    """Crea una cuenta con rol `usuario`. La contraseña se guarda cifrada con bcrypt.
    La cuenta queda pendiente hasta que la persona abra el enlace que se le envía por correo."""
    if _buscar_por_correo(db, datos.correo) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO)

    usuario = Usuario(
        nombre=datos.nombre,
        correo=datos.correo,
        contrasena_hash=cifrar_contrasena(datos.contrasena),
        estado="pendiente" if requiere_aprobacion() else "aprobada",
    )
    # Sin servidor de correo no hay forma de verificar: se confirma sola para no dejar a nadie fuera
    verificacion_activa = smtp_configurado()
    if not verificacion_activa:
        usuario.correo_verificado_en = datetime.now(timezone.utc)
    db.add(usuario)
    try:
        db.commit()
    except IntegrityError:   # dos registros simultáneos con el mismo correo
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO)
    db.refresh(usuario)
    if usuario.estado == "pendiente":
        avisar_solicitud(tareas, db, usuario)
    # Se envía después de responder: el registro no espera al servidor de correo
    if verificacion_activa:
        _enviar_verificacion(tareas, usuario)
    else:
        tareas.add_task(enviar_correo, usuario.correo, *_correo_bienvenida(usuario))
    return usuario


@router.post(
    "/login",
    response_model=TokenSalida,
    summary="Iniciar sesión",
    responses={401: {"model": Error, "description": "Credenciales incorrectas"},
               403: {"model": Error, "description": "Cuenta desactivada"},
               429: {"model": Error, "description": "Bloqueado por intentos fallidos"}},
)
def login(datos: LoginEntrada, db: Session = Depends(get_db)):
    """Devuelve un token JWT. Tras 5 intentos fallidos seguidos la cuenta se bloquea 15 minutos."""
    usuario = _buscar_por_correo(db, datos.correo)
    if usuario is None:
        verificar_contrasena(datos.contrasena, HASH_FICTICIO)   # mismo tiempo de respuesta
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, CREDENCIALES_INCORRECTAS)

    ahora = datetime.now(timezone.utc)
    if usuario.bloqueado_hasta is not None and usuario.bloqueado_hasta > ahora:
        restante = usuario.bloqueado_hasta - ahora
        raise _bloqueado(max(1, -(-int(restante.total_seconds()) // 60)))

    if not verificar_contrasena(datos.contrasena, usuario.contrasena_hash):
        # Incremento en la BD (no en Python) para que dos intentos simultáneos cuenten ambos
        intentos = db.scalar(
            update(Usuario).where(Usuario.id == usuario.id)
            .values(intentos_fallidos=Usuario.intentos_fallidos + 1)
            .returning(Usuario.intentos_fallidos)
        )
        if intentos >= MAX_INTENTOS:
            db.execute(
                update(Usuario).where(Usuario.id == usuario.id)
                .values(intentos_fallidos=0,
                        bloqueado_hasta=ahora + timedelta(minutes=MINUTOS_BLOQUEO))
            )
            db.commit()
            raise _bloqueado(MINUTOS_BLOQUEO)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, CREDENCIALES_INCORRECTAS)

    if not usuario.activo:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "La cuenta está desactivada.")

    # Se avisa solo después de acertar la contraseña, para no revelar qué correos existen
    if not usuario.verificado:
        raise HTTPException(status.HTTP_403_FORBIDDEN, CORREO_SIN_VERIFICAR)
    _exigir_aprobada(usuario)

    if usuario.intentos_fallidos or usuario.bloqueado_hasta:
        usuario.intentos_fallidos = 0
        usuario.bloqueado_hasta = None
        db.commit()

    return TokenSalida(
        access_token=crear_token(usuario),
        expira_en=minutos_expiracion() * 60,
        usuario=UsuarioPublico.model_validate(usuario),
    )


@router.get(
    "/google/config",
    response_model=GoogleConfig,
    summary="Client ID de Google para el botón de acceso",
)
def google_config():
    """El Client ID es público. Si no hay ninguno configurado, la app oculta el botón."""
    ids = google_login.client_ids()
    return GoogleConfig(client_id=ids[0] if ids else None)


@router.post(
    "/google",
    response_model=TokenSalida,
    summary="Iniciar sesión con Google",
    responses={401: {"model": Error, "description": "Token de Google inválido"},
               403: {"model": Error, "description": "Correo sin verificar en Google o cuenta desactivada"},
               503: {"model": Error, "description": "Inicio con Google no configurado"}},
)
def login_google(datos: GoogleEntrada, tareas: BackgroundTasks, db: Session = Depends(get_db)):
    """Recibe el ID token de Google, lo verifica y entrega la sesión normal de Escala.

    Si ya existe una cuenta con ese correo se une a ella (Google confirmó que el correo es de la
    persona); si no, se crea una con una contraseña aleatoria que nadie conoce."""
    try:
        cuenta = google_login.verificar_credencial(datos.credencial)
    except google_login.GoogleNoConfigurado as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error))
    except google_login.CredencialInvalida as error:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(error))
    if not cuenta.correo_verificado:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Google no ha verificado ese correo.")

    usuario = _buscar_por_correo(db, cuenta.correo)
    solicitud_nueva = False
    if usuario is None:
        solicitud_nueva = requiere_aprobacion()
        usuario = Usuario(
            nombre=cuenta.nombre,
            correo=cuenta.correo,
            contrasena_hash=cifrar_contrasena(secrets.token_urlsafe(32)),
            correo_verificado_en=datetime.now(timezone.utc),
            estado="pendiente" if solicitud_nueva else "aprobada",
        )
        db.add(usuario)
        try:
            db.commit()
        except IntegrityError:   # dos accesos simultáneos con el mismo correo
            db.rollback()
            usuario = _buscar_por_correo(db, cuenta.correo)
            if usuario is None:
                raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO)
        else:
            db.refresh(usuario)
    if solicitud_nueva and usuario.estado == "pendiente":
        # Primera vez con ese correo: queda como solicitud y un administrador decide
        avisar_solicitud(tareas, db, usuario)
        return JSONResponse(status_code=status.HTTP_403_FORBIDDEN, content={"detail": SOLICITUD_ENVIADA}, background=tareas)
    if not usuario.activo:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "La cuenta está desactivada.")
    _exigir_aprobada(usuario)
    if not usuario.verificado:   # Google ya confirmó el correo
        usuario.correo_verificado_en = datetime.now(timezone.utc)
        db.commit()

    return TokenSalida(
        access_token=crear_token(usuario),
        expira_en=minutos_expiracion() * 60,
        usuario=UsuarioPublico.model_validate(usuario),
    )


@router.get(
    "/yo",
    response_model=UsuarioPublico,
    summary="Usuario de la sesión actual",
    responses={401: {"model": Error, "description": "Sin token, token inválido o expirado"}},
)
def yo(usuario: Usuario = Depends(get_usuario_actual)):
    """Ruta protegida: requiere el token en el botón **Authorize**."""
    return usuario


@router.post(
    "/verificar",
    response_model=Mensaje,
    summary="Confirmar el correo con el enlace recibido",
    responses={400: {"model": Error, "description": "Enlace inválido o vencido"}},
)
def verificar(datos: VerificarEntrada, tareas: BackgroundTasks, db: Session = Depends(get_db)):
    """Marca el correo como verificado. Repetir el enlace no hace daño."""
    leido = leer_token_verificacion(datos.token)
    usuario = db.get(Usuario, leido[0]) if leido else None
    if usuario is None or not usuario.activo or usuario.correo != leido[1]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, ENLACE_VERIFICACION_INVALIDO)
    if not usuario.verificado:
        usuario.correo_verificado_en = datetime.now(timezone.utc)
        db.commit()
        tareas.add_task(enviar_correo, usuario.correo, *_correo_bienvenida(usuario))
    return Mensaje(detail="Tu correo quedó verificado. Ya puedes iniciar sesión.")


@router.post(
    "/reenviar-verificacion",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=Mensaje,
    summary="Pedir otro enlace de verificación",
    responses={422: {"model": Error, "description": "Correo inválido"}},
)
def reenviar_verificacion(datos: RecuperarEntrada, tareas: BackgroundTasks, db: Session = Depends(get_db)):
    """Responde igual exista o no la cuenta, para no revelar qué correos están registrados."""
    usuario = _buscar_por_correo(db, datos.correo)
    if usuario is not None and usuario.activo and not usuario.verificado and smtp_configurado():
        _enviar_verificacion(tareas, usuario)
    return Mensaje(detail=RESPUESTA_REENVIAR)


# --- Recuperación de contraseña (RF-03) ---------------------------------------

SEGUNDOS_ENTRE_SOLICITUDES = 60   # evita llenar el buzón de alguien con solicitudes
RESPUESTA_RECUPERAR = (
    "Si existe una cuenta con ese correo, recibirás un enlace para restablecer tu contraseña."
)
ENLACE_INVALIDO = "El enlace no es válido o ya expiró. Solicita uno nuevo."


def minutos_recuperacion() -> int:
    return int(os.getenv("RECUPERACION_MINUTOS", "30"))


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _correo_recuperacion(usuario: Usuario, enlace: str, minutos: int) -> tuple[str, str, str]:
    asunto = "Restablece tu contraseña de Escala"
    texto = (
        f"Hola, {usuario.nombre}.\n\n"
        "Recibimos una solicitud para restablecer la contraseña de tu cuenta de Escala.\n"
        f"Abre este enlace para elegir una nueva (vence en {minutos} minutos y solo sirve una vez):\n\n"
        f"{enlace}\n\n"
        "Si no fuiste tú, ignora este correo: tu contraseña no cambiará."
    )
    html = (
        f"<p>Hola, {html_lib.escape(usuario.nombre)}.</p>"
        "<p>Recibimos una solicitud para restablecer la contraseña de tu cuenta de Escala.</p>"
        f'<p><a href="{html_lib.escape(enlace)}">Elegir una nueva contraseña</a></p>'
        f"<p>El enlace vence en {minutos} minutos y solo sirve una vez.</p>"
        "<p>Si no fuiste tú, ignora este correo: tu contraseña no cambiará.</p>"
    )
    return asunto, texto, html


@router.post(
    "/recuperar",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=Mensaje,
    summary="Solicitar enlace para restablecer la contraseña",
    responses={422: {"model": Error, "description": "Correo inválido"}},
)
def recuperar(datos: RecuperarEntrada, tareas: BackgroundTasks, db: Session = Depends(get_db)):
    """Envía por correo un enlace de un solo uso. La respuesta es la misma exista o no la
    cuenta, para no revelar qué correos están registrados."""
    usuario = _buscar_por_correo(db, datos.correo)
    if usuario is None or not usuario.activo:
        return Mensaje(detail=RESPUESTA_RECUPERAR)

    ahora = datetime.now(timezone.utc)
    reciente = db.scalar(
        select(TokenRecuperacion.id).where(
            TokenRecuperacion.usuario_id == usuario.id,
            TokenRecuperacion.fecha_creacion > ahora - timedelta(seconds=SEGUNDOS_ENTRE_SOLICITUDES),
        )
    )
    if reciente is not None:
        return Mensaje(detail=RESPUESTA_RECUPERAR)

    # Un enlace nuevo invalida los anteriores
    db.execute(
        update(TokenRecuperacion)
        .where(TokenRecuperacion.usuario_id == usuario.id, TokenRecuperacion.usado_en.is_(None))
        .values(usado_en=ahora)
    )
    token = secrets.token_urlsafe(32)
    minutos = minutos_recuperacion()
    db.add(TokenRecuperacion(
        usuario_id=usuario.id,
        token_hash=_hash_token(token),
        expira_en=ahora + timedelta(minutes=minutos),
    ))
    db.commit()

    asunto, texto, html = _correo_recuperacion(usuario, f"{_url_frontend()}/?restablecer={token}", minutos)
    # Se envía después de responder: así la respuesta tarda lo mismo exista o no la cuenta
    tareas.add_task(enviar_correo, usuario.correo, asunto, texto, html)
    return Mensaje(detail=RESPUESTA_RECUPERAR)


@router.post(
    "/restablecer",
    response_model=Mensaje,
    summary="Elegir una nueva contraseña con el enlace del correo",
    responses={400: {"model": Error, "description": "Enlace inválido, usado o vencido"},
               422: {"model": Error, "description": "Contraseña inválida"}},
)
def restablecer(datos: RestablecerEntrada, db: Session = Depends(get_db)):
    """Cambia la contraseña, invalida el enlace, desbloquea la cuenta y cierra las sesiones abiertas."""
    ahora = datetime.now(timezone.utc)
    registro = db.scalar(
        select(TokenRecuperacion)
        .where(TokenRecuperacion.token_hash == _hash_token(datos.token))
        .with_for_update()   # dos envíos simultáneos del mismo enlace: solo uno gana
    )
    if registro is None or registro.usado_en is not None or registro.expira_en <= ahora:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, ENLACE_INVALIDO)

    usuario = db.get(Usuario, registro.usuario_id)
    if usuario is None or not usuario.activo:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, ENLACE_INVALIDO)

    usuario.contrasena_hash = cifrar_contrasena(datos.contrasena)
    usuario.contrasena_actualizada = ahora
    if usuario.correo_verificado_en is None:   # abrir el enlace del correo también prueba que es suyo
        usuario.correo_verificado_en = ahora
    usuario.intentos_fallidos = 0
    usuario.bloqueado_hasta = None
    db.execute(
        update(TokenRecuperacion)
        .where(TokenRecuperacion.usuario_id == usuario.id, TokenRecuperacion.usado_en.is_(None))
        .values(usado_en=ahora)
    )
    db.commit()
    return Mensaje(detail="Tu contraseña se actualizó. Ya puedes iniciar sesión.")
