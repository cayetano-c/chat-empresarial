"""Pruebas del servicio de autenticación. Siguen el plan de pruebas de seguridad
(PS-01, PS-02, PS-06, PS-07, PS-09) y no guardan contraseñas fijas: cada prueba genera la suya."""
import dataclasses
import secrets
import sqlite3
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import security
from app.clock import to_iso, utcnow
from app.config import Settings
from app.main import LOGIN_ERROR, create_app


@pytest.fixture
def password():
    return secrets.token_urlsafe(12)


@pytest.fixture
def settings(tmp_path):
    return Settings(
        jwt_secret=secrets.token_hex(32),
        db_path=str(tmp_path / "auth.db"),
        service_key=secrets.token_hex(16),
        rate_limit_per_minute=1000,  # alto, para que no interfiera salvo en su propia prueba
    )


def make_client(settings, password):
    app = create_app(settings)
    app.state.db.create_user("ana", "Ana Torres", security.hash_password(password))
    return TestClient(app)


@pytest.fixture
def api(settings, password):
    return make_client(settings, password)


def login(api, username, password):
    return api.post("/auth/login", json={"username": username, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def run_sql(settings, sql, params=()):
    conn = sqlite3.connect(settings.db_path)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


# ---------- PS-01: inicio de sesión correcto ----------
def test_login_validar_logout(api, password):
    resp = login(api, "ana", password)
    assert resp.status_code == 200
    token = resp.json()["access_token"]

    resp = api.get("/auth/validar", headers=bearer(token))
    assert resp.status_code == 200
    assert resp.json() == {"username": "ana"}

    assert api.post("/auth/logout", headers=bearer(token)).status_code == 200
    # Tras cerrar sesión, el token deja de servir (RF-04).
    assert api.get("/auth/validar", headers=bearer(token)).status_code == 401


def test_usuario_se_normaliza(api, password):
    assert login(api, "  ANA ", password).status_code == 200


# ---------- credenciales incorrectas: mensaje genérico ----------
def test_contrasena_incorrecta_y_usuario_inexistente_dan_el_mismo_error(api):
    wrong = login(api, "ana", "contraseña-equivocada")
    unknown = login(api, "pepe", "cualquier-cosa")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"error": LOGIN_ERROR}


# ---------- PS-02: bloqueo tras 5 intentos fallidos ----------
def test_bloqueo_tras_cinco_intentos(api, settings, password):
    for _ in range(5):
        assert login(api, "ana", "mala-contraseña").status_code == 401
    # El sexto intento se rechaza aunque la contraseña sea correcta.
    assert login(api, "ana", password).status_code == 401

    # Pasados los 10 minutos del bloqueo, vuelve a funcionar.
    past = to_iso(utcnow() - timedelta(minutes=1))
    run_sql(settings, "UPDATE users SET locked_until = ? WHERE username = 'ana'", (past,))
    assert login(api, "ana", password).status_code == 200


def test_login_correcto_reinicia_el_contador(api, password):
    for _ in range(4):
        login(api, "ana", "mala-contraseña")
    assert login(api, "ana", password).status_code == 200
    for _ in range(4):  # otros 4 fallos no deben bloquear
        login(api, "ana", "mala-contraseña")
    assert login(api, "ana", password).status_code == 200


# ---------- PS-07: límite de peticiones ----------
def test_limite_de_peticiones(settings, password):
    api = make_client(dataclasses.replace(settings, rate_limit_per_minute=5), password)
    codes = [login(api, "pepe", "x").status_code for _ in range(8)]
    assert codes[:5] == [401] * 5
    assert codes[5:] == [429] * 3


# ---------- tokens inválidos ----------
def test_validar_sin_token_o_con_token_falso(api):
    assert api.get("/auth/validar").status_code == 401
    assert api.get("/auth/validar", headers=bearer("esto.no.es.un.jwt")).status_code == 401
    resp = api.get("/auth/validar", headers={"Authorization": "Basic abc"})
    assert resp.status_code == 401
    assert resp.json() == {"error": "token inválido o vencido"}


def test_token_firmado_con_otra_clave_se_rechaza(api, settings, password):
    login(api, "ana", password)  # crea una sesión real
    fake = security.create_token(
        "ana", "sesion-inventada", dataclasses.replace(settings, jwt_secret=secrets.token_hex(32)), utcnow())[0]
    assert api.get("/auth/validar", headers=bearer(fake)).status_code == 401


# ---------- PS-09: vencimiento por inactividad ----------
def test_sesion_vence_a_los_30_minutos_sin_actividad(api, settings, password):
    token = login(api, "ana", password).json()["access_token"]
    old = to_iso(utcnow() - timedelta(minutes=31))
    run_sql(settings, "UPDATE sessions SET last_activity = ?", (old,))
    assert api.get("/auth/validar", headers=bearer(token)).status_code == 401


def test_la_actividad_renueva_la_sesion(api, settings, password):
    token = login(api, "ana", password).json()["access_token"]
    recent = to_iso(utcnow() - timedelta(minutes=20))
    run_sql(settings, "UPDATE sessions SET last_activity = ?", (recent,))
    assert api.get("/auth/validar", headers=bearer(token)).status_code == 200  # renueva
    assert api.get("/auth/validar", headers=bearer(token)).status_code == 200


# ---------- PS-06: contraseñas con hash Argon2 ----------
def test_la_contrasena_se_guarda_con_argon2(api, settings, password):
    conn = sqlite3.connect(settings.db_path)
    stored = conn.execute("SELECT password_hash FROM users WHERE username = 'ana'").fetchone()[0]
    conn.close()
    assert stored.startswith("$argon2")
    assert password not in stored


# ---------- consulta de usuarios (solo servidor de chat) ----------
def test_consulta_de_usuarios_con_clave_de_servicio(api, settings):
    key = {"X-Service-Key": settings.service_key}
    assert api.get("/auth/usuarios/ana", headers=key).json() == {"exists": True}
    assert api.get("/auth/usuarios/ANA", headers=key).json() == {"exists": True}
    assert api.get("/auth/usuarios/pepe", headers=key).json() == {"exists": False}


def test_consulta_de_usuarios_sin_clave_o_con_clave_incorrecta(api):
    assert api.get("/auth/usuarios/ana").status_code == 403
    assert api.get("/auth/usuarios/ana", headers={"X-Service-Key": "otra"}).status_code == 403


# ---------- datos inválidos y registro de uso ----------
def test_cuerpo_invalido_da_400_con_formato_de_error(api):
    resp = api.post("/auth/login", json={"username": "ana"})
    assert resp.status_code == 400
    assert "error" in resp.json()


def test_se_registran_las_acciones(api, settings, password):
    login(api, "ana", "mala")
    token = login(api, "ana", password).json()["access_token"]
    api.post("/auth/logout", headers=bearer(token))
    conn = sqlite3.connect(settings.db_path)
    rows = conn.execute("SELECT action, success FROM usage_log ORDER BY id").fetchall()
    conn.close()
    assert rows == [("login", 0), ("login", 1), ("logout", 1)]
