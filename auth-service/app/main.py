"""Servicio de autenticación del chat empresarial.

Endpoints:
  POST /auth/login           inicia sesión y entrega un JWT           (CU-01)
  GET  /auth/validar         comprueba un token y devuelve el usuario (lo usa el servidor de chat)
  POST /auth/logout          cierra la sesión                          (CU-04)
  GET  /auth/usuarios/{u}    dice si un usuario existe (solo con la clave de servicio)
  GET  /health               comprobación de que el servicio está activo

Se arranca con:  uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
"""
import hmac
import secrets
from datetime import timedelta
from typing import Optional

import jwt
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import security
from .clock import from_iso, utcnow
from .config import Settings
from .database import Database
from .limits import RateLimiter

# Mensajes genéricos: no revelan si el usuario existe o si la cuenta está bloqueada.
LOGIN_ERROR = "Credenciales inválidas o cuenta bloqueada"
TOKEN_ERROR = "token inválido o vencido"


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconocida"


def _bearer(authorization: Optional[str]) -> str:
    prefix = "Bearer "
    if not authorization or not authorization.startswith(prefix):
        return ""
    return authorization[len(prefix):].strip()


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or Settings.from_env()
    db = Database(settings.db_path)
    limiter = RateLimiter(settings.rate_limit_per_minute, 60)

    app = FastAPI(title="Servicio de autenticación del chat empresarial")
    app.state.db = db
    app.state.settings = settings

    # Todos los errores salen como {"error": "mensaje"}, igual que el servidor de chat en Go.
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code,
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse({"error": "Datos inválidos: se esperan usuario y contraseña"}, status_code=400)

    def session_from_header(authorization: Optional[str], allow_expired: bool = False):
        """Devuelve la sesión a la que pertenece el token, o lanza 401."""
        token = _bearer(authorization)
        if not token:
            raise HTTPException(status_code=401, detail=TOKEN_ERROR)
        try:
            claims = security.decode_token(token, settings, verify_exp=not allow_expired)
        except jwt.InvalidTokenError:
            raise HTTPException(status_code=401, detail=TOKEN_ERROR)
        session = db.get_session(claims["jti"])
        if session is None or session["username"] != claims["sub"]:
            raise HTTPException(status_code=401, detail=TOKEN_ERROR)
        return session

    # ---------- CU-01: iniciar sesión ----------
    @app.post("/auth/login")
    def login(body: LoginRequest, request: Request):
        ip = _client_ip(request)
        now = utcnow()

        # RF-SEC-06: límite de peticiones de inicio de sesión por minuto y por IP.
        if not limiter.allow(ip):
            db.log_action(None, "login", False, ip, "limite_de_peticiones", now)
            raise HTTPException(status_code=429, detail="Demasiadas peticiones, intenta más tarde",
                                headers={"Retry-After": "60"})

        username = body.username.strip().lower()
        user = db.get_user(username)

        if user is None:
            security.fake_verify(body.password)
            db.log_action(username, "login", False, ip, "usuario_inexistente", now)
            raise HTTPException(status_code=401, detail=LOGIN_ERROR)

        # RF-SEC-06: cuenta bloqueada; se rechaza aunque la contraseña sea correcta.
        if user["locked_until"] and from_iso(user["locked_until"]) > now:
            db.log_action(username, "login", False, ip, "cuenta_bloqueada", now)
            raise HTTPException(status_code=401, detail=LOGIN_ERROR)

        if not security.verify_password(user["password_hash"], body.password):
            locked = db.register_failed_attempt(
                username, settings.max_failed_attempts, settings.lock_minutes, now)
            db.log_action(username, "login", False, ip,
                          "bloqueo_activado" if locked else "contrasena_incorrecta", now)
            raise HTTPException(status_code=401, detail=LOGIN_ERROR)

        db.reset_failed_attempts(username)
        session_id = secrets.token_hex(16)
        token, expires_at = security.create_token(username, session_id, settings, now)
        db.create_session(session_id, username, now, expires_at)
        db.log_action(username, "login", True, ip, "", now)
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": settings.inactivity_minutes * 60,
        }

    # ---------- validación del token (la usa el servidor de chat en cada petición) ----------
    @app.get("/auth/validar")
    def validar(authorization: Optional[str] = Header(default=None)):
        now = utcnow()
        session = session_from_header(authorization)
        if session["ended_at"] is not None:
            raise HTTPException(status_code=401, detail=TOKEN_ERROR)

        # RF-SEC-05: la sesión vence a los 30 minutos sin actividad.
        limit = from_iso(session["last_activity"]) + timedelta(minutes=settings.inactivity_minutes)
        if now > limit:
            db.end_session(session["id"], limit)
            raise HTTPException(status_code=401, detail=TOKEN_ERROR)

        db.touch_session(session["id"], now)
        return {"username": session["username"]}

    # ---------- CU-04: cerrar sesión ----------
    @app.post("/auth/logout")
    def logout(request: Request, authorization: Optional[str] = Header(default=None)):
        now = utcnow()
        session = session_from_header(authorization, allow_expired=True)
        if session["ended_at"] is None:
            # Si ya había vencido por inactividad, se cierra con la hora en que venció.
            limit = from_iso(session["last_activity"]) + timedelta(minutes=settings.inactivity_minutes)
            db.end_session(session["id"], min(now, limit))
            db.log_action(session["username"], "logout", True, _client_ip(request), "", now)
        return {"message": "Sesión cerrada"}

    # ---------- consulta de usuarios, solo para el servidor de chat ----------
    @app.get("/auth/usuarios/{username}")
    def user_exists(username: str, x_service_key: Optional[str] = Header(default=None)):
        allowed = bool(settings.service_key) and bool(x_service_key) and hmac.compare_digest(
            x_service_key.encode("utf-8"), settings.service_key.encode("utf-8"))
        if not allowed:
            raise HTTPException(status_code=403, detail="No autorizado")
        return {"exists": db.user_exists(username.strip().lower())}

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app
