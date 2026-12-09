# auth-service: servicio de autenticación (FastAPI)

Servicio que controla quién puede entrar al chat empresarial. Valida usuario y contraseña, entrega un token firmado (JWT) y lo comprueba cada vez que el servidor de chat en Go se lo pide. Cumple el diseño de seguridad de la Fase 2 (fundamentos de seguridad).

## Requisitos

Python 3.10 o superior. Las librerías están en `requirements.txt`: FastAPI, Uvicorn, argon2-cffi (hash de contraseñas) y PyJWT (tokens).

## Instalación

Desde la carpeta `auth-service`:

```bash
python -m venv .venv
source .venv/bin/activate          # en Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

## Configuración

Los secretos no se escriben en el código ni se suben al repositorio: se leen de variables de entorno.

```bash
export AUTH_JWT_SECRET=$(python -c "import secrets; print(secrets.token_hex(32))")
export AUTH_SERVICE_KEY=$(python -c "import secrets; print(secrets.token_hex(16))")
```

`AUTH_JWT_SECRET` es la clave con la que se firman los tokens (mínimo 32 caracteres) y es obligatoria. `AUTH_SERVICE_KEY` es la clave que usa el servidor de chat para preguntar si un usuario existe; hay que dar el mismo valor al servidor de chat. Opcionales: `AUTH_DB_PATH` (por defecto `auth.db`), `AUTH_INACTIVITY_MINUTES` (30), `AUTH_TOKEN_MAX_HOURS` (8), `AUTH_MAX_FAILED_ATTEMPTS` (5), `AUTH_LOCK_MINUTES` (10) y `AUTH_RATE_LIMIT_PER_MINUTE` (100).

## Crear usuarios

La contraseña se pide por teclado y se guarda solo como hash Argon2:

```bash
python scripts/create_user.py ana --display-name "Ana Torres"
python scripts/create_user.py luis
```

## Iniciar el servicio

```bash
uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
```

La documentación interactiva queda en `http://127.0.0.1:8000/docs`.

## Endpoints

`POST /auth/login` recibe `{"username": "...", "password": "..."}` y devuelve el token (`access_token`). Si las credenciales son incorrectas, el usuario no existe o la cuenta está bloqueada, responde 401 con el mismo mensaje genérico. Responde 429 si se supera el límite de peticiones.

`GET /auth/validar` recibe el encabezado `Authorization: Bearer <token>` y devuelve `{"username": "..."}`. Responde 401 si el token es inválido, vencido o la sesión ya se cerró. Cada consulta válida renueva la actividad de la sesión.

`POST /auth/logout` cierra la sesión y deja de servir el token.

`GET /auth/usuarios/{usuario}` devuelve `{"exists": true|false}`. Solo responde si se envía el encabezado `X-Service-Key` correcto; lo usa el servidor de chat para comprobar el destinatario de un mensaje.

`GET /health` indica que el servicio está activo. Todos los errores se devuelven como `{"error": "mensaje"}`, igual que el servidor en Go.

## Controles de seguridad implementados

Las contraseñas se guardan con Argon2id y una sal aleatoria por usuario (RF-SEC-02, CTRL-02). Tras 5 intentos fallidos seguidos la cuenta se bloquea 10 minutos, y el sexto intento se rechaza aunque la contraseña sea correcta (RF-SEC-06). El inicio de sesión admite como máximo 100 peticiones por minuto por IP y las demás reciben 429; el límite se aplica solo al login porque el servidor de chat llama a `/auth/validar` en cada petición de los clientes. La sesión vence a los 30 minutos sin actividad (RF-SEC-05, CTRL-06), con un tope absoluto de 8 horas por token. Cada inicio de sesión, cierre e intento fallido queda en la tabla `usage_log` con usuario, fecha, hora e IP (RF-05). Los mensajes de error no revelan si un usuario existe.

## Pendiente

Cifrado TLS 1.3 entre componentes (RF-SEC-04, CTRL-01): por ahora la comunicación es HTTP, pensada para el entorno de laboratorio. Cifrado AES-256-GCM de los mensajes en reposo (CTRL-07), que le corresponde al servidor de chat. El límite de peticiones se guarda en memoria, así que se reinicia si se reinicia el servicio.

## Pruebas

```bash
pytest
```

Las pruebas siguen el plan de pruebas de seguridad: inicio de sesión correcto, bloqueo tras 5 intentos, límite de peticiones, token falso o de otra clave, vencimiento por inactividad, contraseñas con hash Argon2 y registro de acciones. Generan sus propias contraseñas, no hay credenciales en el repositorio.
