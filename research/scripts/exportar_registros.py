"""Exporta los registros del sistema a CSV para el analisis estadistico (RF-EST-01).

Se ejecuta en la laptop servidor, desde la carpeta raiz del repositorio:
    python exportar_registros.py --db auth-service/auth.db --mensajes app-go/data/messages.json

Genera en la carpeta actual:
    registro_uso.csv   (tabla usage_log: inicios, fallos, bloqueos y cierres de sesion)
    sesiones.csv       (tabla sessions: inicio, ultima actividad y cierre de cada sesion)
    mensajes.csv       (de, para, largo del texto y fecha; SIN el texto del mensaje)

No exporta contrasenas, hashes ni el contenido de los mensajes.
"""
import argparse
import csv
import json
import sqlite3
from pathlib import Path


def exportar_tabla(con, consulta, columnas, archivo):
    filas = con.execute(consulta).fetchall()
    with open(archivo, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(columnas)
        w.writerows(filas)
    print(f"{archivo}: {len(filas)} filas")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="auth-service/auth.db")
    p.add_argument("--mensajes", default="app-go/data/messages.json")
    a = p.parse_args()

    con = sqlite3.connect(a.db)
    exportar_tabla(con, "SELECT id, username, action, success, ip, detail, created_at FROM usage_log ORDER BY id",
                   ["id", "usuario", "accion", "exito", "ip", "detalle", "fecha_hora"], "registro_uso.csv")
    exportar_tabla(con, "SELECT username, started_at, last_activity, expires_at, ended_at FROM sessions ORDER BY started_at",
                   ["usuario", "inicio", "ultima_actividad", "vence", "fin"], "sesiones.csv")
    con.close()

    ruta = Path(a.mensajes)
    if ruta.exists():
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        lista = datos if isinstance(datos, list) else datos.get("messages", [])
        with open("mensajes.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["de", "para", "largo_texto", "fecha_hora"])
            for m in lista:
                w.writerow([m.get("from"), m.get("to"), len(m.get("text", "")), m.get("created_at") or m.get("timestamp")])
        print(f"mensajes.csv: {len(lista)} filas")
    else:
        print(f"No se encontro {ruta}; se omite mensajes.csv")


if __name__ == "__main__":
    main()
