# app-go: cliente y servidor del chat en Go

Contiene los dos programas en Go del chat empresarial. Se ejecutan por separado y se comunican por HTTP con datos en JSON.

- `cmd/server`: servidor de chat. Recibe, valida y guarda los mensajes.
- `cmd/client`: cliente de consola del empleado. Inicia sesión, envía mensajes, consulta el historial y cierra sesión.

La autenticación la hace el servicio FastAPI de `../auth-service`. Las instrucciones completas de instalación están en el README de la raíz del repositorio.

## Ejecución

Con el servicio FastAPI en marcha y la variable `AUTH_SERVICE_KEY` definida:

```bash
go run ./cmd/server -host 0.0.0.0 -port 8080 -auth-url http://127.0.0.1:8000
go run ./cmd/client -host 127.0.0.1 -port 8080 -auth-url http://127.0.0.1:8000
```

Modo de prueba, sin FastAPI ni contraseña (usuarios ana, luis y marta de `data/users.json`):

```bash
go run ./cmd/server
go run ./cmd/client
```

## Paquetes

| Paquete | Responsabilidad |
|---|---|
| `internal/models` | Entidades `User` y `Message`, con sus constructores y validaciones |
| `internal/storage` | Almacén de mensajes en un archivo JSON (interfaz `MessageStore`, struct `Store`) |
| `internal/auth` | Interfaz `Authenticator` y sus implementaciones: `MockAuth` (prueba) y `FastAPIAuth` (servicio real) |
| `internal/services` | Lógica del chat: enviar, mensajes nuevos e historial paginado (`ChatService`) |
| `internal/handlers` | Endpoints HTTP del servidor y traducción de errores a códigos HTTP |
| `internal/apiclient` | Comunicación del cliente con el servidor de chat y con FastAPI |

Las dependencias van en un solo sentido: `handlers` usa `services`, que usa `storage`, `auth` y `models`. Ningún paquete de abajo conoce a los de arriba.

## Pruebas

```bash
go test ./...
```

Hay pruebas en los seis paquetes de `internal/`.
