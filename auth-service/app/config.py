"""Configuración del servicio. Se lee de variables de entorno para no dejar
secretos escritos en el código ni en el repositorio."""
import os
from dataclasses import dataclass

MIN_SECRET_LENGTH = 32


def default_db_path() -> str:
    return os.environ.get("AUTH_DB_PATH", "auth.db")


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "")
    if raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        raise RuntimeError(f"La variable {name} debe ser un número entero.")


@dataclass(frozen=True)
class Settings:
    jwt_secret: str                    # clave para firmar los JWT
    db_path: str = "auth.db"           # base de datos SQLite
    inactivity_minutes: int = 30       # RF-SEC-05: la sesión vence a los 30 min sin actividad
    token_max_hours: int = 8           # vida máxima absoluta de un token
    max_failed_attempts: int = 5       # RF-SEC-06: intentos fallidos seguidos
    lock_minutes: int = 10             # RF-SEC-06: duración del bloqueo
    rate_limit_per_minute: int = 100   # RF-SEC-06: peticiones de login por minuto y por IP
    service_key: str = ""              # clave que usa el servidor de chat para consultar usuarios

    @classmethod
    def from_env(cls) -> "Settings":
        secret = os.environ.get("AUTH_JWT_SECRET", "")
        if len(secret) < MIN_SECRET_LENGTH:
            raise RuntimeError(
                "Define la variable de entorno AUTH_JWT_SECRET con al menos "
                f"{MIN_SECRET_LENGTH} caracteres (ver el README)."
            )
        return cls(
            jwt_secret=secret,
            db_path=default_db_path(),
            inactivity_minutes=_int_env("AUTH_INACTIVITY_MINUTES", 30),
            token_max_hours=_int_env("AUTH_TOKEN_MAX_HOURS", 8),
            max_failed_attempts=_int_env("AUTH_MAX_FAILED_ATTEMPTS", 5),
            lock_minutes=_int_env("AUTH_LOCK_MINUTES", 10),
            rate_limit_per_minute=_int_env("AUTH_RATE_LIMIT_PER_MINUTE", 100),
            service_key=os.environ.get("AUTH_SERVICE_KEY", ""),
        )
