"""Contraseñas (Argon2) y tokens (JWT firmado)."""
from datetime import datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .config import Settings

# Argon2id: genera una sal única y aleatoria en cada hash (CTRL-02, RF-SEC-02).
_hasher = PasswordHasher()
_dummy_hash = None


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def fake_verify(password: str) -> None:
    """Gasta el mismo tiempo que una verificación real. Se usa cuando el usuario
    no existe, para que la respuesta no revele si el usuario está registrado."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = _hasher.hash("contraseña-de-relleno")
    verify_password(_dummy_hash, password)


def create_token(username: str, jti: str, settings: Settings, now: datetime):
    """Crea un JWT firmado. Devuelve (token, momento_en_que_vence)."""
    expires_at = now + timedelta(hours=settings.token_max_hours)
    payload = {
        "sub": username,
        "jti": jti,                      # identifica la sesión en la base de datos
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256"), expires_at


def decode_token(token: str, settings: Settings, verify_exp: bool = True) -> dict:
    """Comprueba la firma y devuelve los datos del token.
    Lanza jwt.InvalidTokenError si no sirve."""
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=["HS256"],
        options={"verify_exp": verify_exp, "require": ["sub", "jti"]},
    )
