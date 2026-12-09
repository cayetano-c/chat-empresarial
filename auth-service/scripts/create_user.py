"""Crea un usuario en la base de datos del servicio.

Uso (desde la carpeta auth-service):
    python scripts/create_user.py ana --display-name "Ana Torres"

La contraseña se pide por teclado (no se muestra ni se guarda en texto plano).
"""
import argparse
import getpass
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from app import security  # noqa: E402
from app.config import default_db_path  # noqa: E402
from app.database import Database  # noqa: E402

USERNAME_PATTERN = re.compile(r"^[a-z0-9_]{3,20}$")  # igual que en el cliente y servidor en Go
MIN_PASSWORD_LENGTH = 8


def main() -> int:
    parser = argparse.ArgumentParser(description="Crea un usuario del chat empresarial.")
    parser.add_argument("username", help="3 a 20 caracteres: minúsculas, números o guion bajo")
    parser.add_argument("--display-name", default="", help="nombre para mostrar (opcional)")
    args = parser.parse_args()

    username = args.username.strip().lower()
    if not USERNAME_PATTERN.match(username):
        print("Error: el usuario debe tener 3 a 20 caracteres (minúsculas, números o _).")
        return 1

    password = getpass.getpass("Contraseña: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        print(f"Error: la contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
        return 1
    if password != getpass.getpass("Repite la contraseña: "):
        print("Error: las contraseñas no coinciden.")
        return 1

    db = Database(default_db_path())
    try:
        db.create_user(username, args.display_name.strip() or username, security.hash_password(password))
    except sqlite3.IntegrityError:
        print(f"Error: el usuario '{username}' ya existe.")
        return 1
    print(f"Usuario '{username}' creado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
