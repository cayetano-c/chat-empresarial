# Chat Empresarial (Cliente-Servidor en Go con FastAPI)

Proyecto Integrador, Tercer Nivel
Universidad Internacional del Ecuador, Facultad de Ciencias Técnicas
Ingeniería en Sistemas de Información

## Integrantes

- Darwin Alcarraz
- José Almeida
- Cayetano Córdova

## Descripción del sistema

Muchas empresas pequeñas y equipos de trabajo se comunican por WhatsApp o Telegram, y así la empresa no controla nada de esas conversaciones: las decisiones quedan en el celular de cada persona, no se sabe quién ve la información y no hay registro de uso.

Para resolverlo proponemos un chat empresarial interno y cerrado, para una empresa con dos sedes, con tres componentes de software:

- **Cliente en Go:** la aplicación del empleado para iniciar sesión, enviar mensajes y ver el historial.
- **Servidor de chat en Go:** Recibe, valida y guarda los mensajes, y los entrega al destinatario.
- **Servicio de autenticación en FastAPI:** Comprueba usuario y contraseña, entrega el token de sesión y lo valida.

Los componentes se comunican por HTTP con datos en JSON y funcionan sobre una red de dos sedes, con un router OpenWrt (Raspberry Pi) en cada una, VLAN separadas (10 Usuarios, 20 Servidores, 30 Invitados y 99 Administración), OSPF sobre un enlace Wi-Fi compartido y direccionamiento VLSM desde 10.10.0.0/16.
En la versión final están implementados el inicio y cierre de sesión con el servicio FastAPI (contraseñas con Argon2id y tokens JWT), el envío y la recepción de mensajes, el historial por páginas y el registro de uso (RF-05) en la tabla `usage_log`. El modo de prueba con usuarios simulados se conserva solo para ejecutar el chat sin FastAPI.
Cliente (Go) ──1. usuario y contraseña──▶ FastAPI (:8000)
     │       ◀──2. token JWT─────────────┘        ▲
     │                                            │ 4. ¿token válido? ¿usuario existe?
     └──3. petición + token──▶ Servidor de chat (:8080)

## Casos de uso principales

CU-01 Iniciar sesión	Cliente → POST /auth/login (FastAPI)
CU-02 Enviar mensaje	Cliente → POST /api/mensajes (servidor de chat)
CU-03 Consultar historial	Cliente → GET /api/historial (por páginas de 50)
CU-04 Cerrar sesión	Cliente → POST /auth/logout (FastAPI)
RF-02 Recibir mensajes nuevos	El cliente consulta GET /api/mensajes/nuevos cada 3 segundos
RF-05 Registro de uso	FastAPI guarda cada inicio de sesión, intento fallido y cierre en la tabla usage_log

## Funcionalidades
Inicio y cierre de sesión con usuario y contraseña reales, validados por el servicio FastAPI (token JWT; la sesión vence a los 30 minutos sin actividad).
Bloqueo de la cuenta tras 5 intentos fallidos y límite de 100 intentos por minuto por IP.
Registro de uso (inicios, intentos fallidos, bloqueos y cierres de sesión) en la tabla usage_log.
Envío de mensajes de texto entre dos usuarios registrados.
Recepción de mensajes nuevos
Historial de una conversación, por páginas de 50 mensajes y ordenado por fecha.
Guardado de los mensajes en un archivo JSON, que se recarga al reiniciar el servidor.
Validaciones y mensajes de error claros (mensaje vacío, destinatario inexistente, token inválido, servidor apagado, etc.).
IP y puerto configurables en el servidor y en el cliente.
Pruebas automáticas en los seis paquetes del proyecto.

## Requisitos de software
Go, en la versión indicada en app-go/go.mod
Python 3.10 o superior
curl (opcional, para probar la API a mano)

## Instalación y Ejecución
0. Clonacion del Repositorio (En caso de requerirse)
git clone https://github.com/cayetano-c/chat-empresarial.git
cd chat-empresarial
### Paso 1. Instalar FastAPI y crear los secretos (una sola vez)
 
En la terminal 1:
 
```bash
cd "$(git rev-parse --show-toplevel)/auth-service"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
 
# Genera las dos claves secretas y las guarda en ~/chat-secrets.sh,
# fuera del repositorio, para que nunca se suban a GitHub
python3 -c "import secrets; print('export AUTH_JWT_SECRET=' + secrets.token_hex(32)); print('export AUTH_SERVICE_KEY=' + secrets.token_hex(16))" > ~/chat-secrets.sh
source ~/chat-secrets.sh
 
# Crea los tres usuarios. Cada comando pide la contraseña dos veces
# (mínimo 8 caracteres; no se muestra al escribirla)
python3 scripts/create_user.py ana   --display-name "Ana Torres"
python3 scripts/create_user.py luis  --display-name "Luis Pérez"
python3 scripts/create_user.py marta --display-name "Marta Gómez"
```
 
### Paso 2. Iniciar el servicio de autenticación
 
En la terminal 1:
 
```bash
cd "$(git rev-parse --show-toplevel)/auth-service"
source .venv/bin/activate
source ~/chat-secrets.sh
uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
```
 
Debe aparecer `Uvicorn running on http://0.0.0.0:8000`. Deja esta terminal abierta.
 
### Paso 3. Iniciar el servidor de chat
 
En la terminal 2:
 
```bash
cd "$(git rev-parse --show-toplevel)/app-go"
source ~/chat-secrets.sh
go run ./cmd/server -host 0.0.0.0 -port 8080 -auth-url http://127.0.0.1:8000
```
 
Debe aparecer `Autenticación: servicio FastAPI en http://127.0.0.1:8000` y `Servidor de chat escuchando en http://0.0.0.0:8080`. Deja esta terminal abierta.
 
### Paso 4. Iniciar los clientes
 
En la terminal 3 (por ejemplo, como ana):
 
```bash
cd "$(git rev-parse --show-toplevel)/app-go"
go run ./cmd/client -host 127.0.0.1 -port 8080 -auth-url http://127.0.0.1:8000
```
 
En la terminal 4 (por ejemplo, como luis), el mismo comando:
 
```bash
cd "$(git rev-parse --show-toplevel)/app-go"
go run ./cmd/client -host 127.0.0.1 -port 8080 -auth-url http://127.0.0.1:8000
```
 
Cada cliente pide el usuario y la contraseña creados en el paso 1 y luego muestra el menú: `1) Enviar mensaje  2) Ver historial  3) Cerrar sesión`. Los mensajes que recibe un usuario aparecen solos en su terminal como `[nuevo]`.
 
### Paso 5. Ejecutar las pruebas automáticas
 
```bash
cd "$(git rev-parse --show-toplevel)/app-go"
go test ./...
cd "$(git rev-parse --show-toplevel)/auth-service"
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

## Parámetros configurables
 
**Servidor** (`go run ./cmd/server`)
 
| Parámetro | Por defecto | Descripción |
|---|---|---|
| `-host` | `127.0.0.1` | IP en la que escucha. Con `0.0.0.0` acepta conexiones de otros equipos. |
| `-port` | `8080` | Puerto del servidor. |
| `-auth-url` | vacío | Dirección del servicio FastAPI. Vacío = modo de prueba. |
| `-data` | `data/messages.json` | Archivo donde se guardan los mensajes. |
| `-users` | `data/users.json` | Usuarios de prueba (solo en modo de prueba). |
| `AUTH_SERVICE_KEY` | (variable de entorno) | Clave compartida con FastAPI para consultar si un usuario existe. |
 
**Cliente** (`go run ./cmd/client`)
 
| Parámetro | Por defecto | Descripción |
|---|---|---|
| `-host` | `127.0.0.1` | IP del servidor de chat. |
| `-port` | `8080` | Puerto del servidor de chat. |
| `-auth-url` | vacío | Dirección del servicio FastAPI. Vacío = modo de prueba. |

## Datos de Prueba
app-go/data/users.json: tres usuarios registrados, ana, luis y marta.
Solo se usan en el modo de prueba (sin `-auth-url`): el token de cada usuario es demo- más su nombre (por ejemplo demo-ana). No son credenciales reales. En el modo normal los usuarios se crean con `auth-service/scripts/create_user.py`.

## API
 **Servidor de chat** (todas las rutas exigen `Authorization: Bearer <token>`)
| Método y ruta | Descripción | Respuesta correcta |
|---|---|---|
| `POST /api/mensajes` | Envía `{"to": "luis", "text": "hola"}` | 201 con el mensaje creado |
| `GET /api/mensajes/nuevos?desde=ID` | Mensajes recibidos después del ID indicado | 200 con una lista |
| `GET /api/historial?con=usuario&pagina=N` | Historial con otro usuario, 50 por página | 200 con una lista |
**Servicio FastAPI** 
| Método y ruta | Descripción |
|---|---|
| `POST /auth/login` | Recibe usuario y contraseña; devuelve `access_token` |
| `GET /auth/validar` | Comprueba el token; lo usa el servidor de chat en cada petición |
| `POST /auth/logout` | Cierra la sesión; el token deja de servir |
| `GET /auth/usuarios/{usuario}` | Indica si el usuario existe (solo con `X-Service-Key`) |
| `GET /health` | Estado del servicio |

## Manejo de errores
 
Todos los errores se devuelven en el mismo formato: `{"error": "mensaje"}`.
 
| Código | Cuándo ocurre | Ejemplo |
|---|---|---|
| 400 | Datos inválidos o solicitud incorrecta | Mensaje vacío, más de 500 caracteres, JSON inválido, página 0, enviarse un mensaje a sí mismo |
| 401 | No autenticado | Sin token, token falso, vencido o de una sesión cerrada; contraseña incorrecta |
| 404 | Recurso inexistente | Destinatario que no existe |
| 405 | Método no permitido | `GET /api/mensajes` |
| 429 | Demasiados intentos de inicio de sesión | Más de 100 por minuto desde la misma IP |
| 500 | Error interno | No se pudo escribir el archivo de mensajes |
| 503 | Servicio de autenticación no disponible | FastAPI apagado |
 
En el cliente, si el servidor no responde se muestra `[!] Sin conexión con el servidor` una sola vez y `[ok] Conexión recuperada` cuando vuelve. Si la sesión vence, el cliente regresa al inicio de sesión.

## Seguridad
 
- Las contraseñas se guardan con hash **Argon2id** y una sal aleatoria por usuario; nunca en texto plano ni con cifrado reversible.
- El token es un **JWT** firmado (HS256). La sesión vence a los 30 minutos sin actividad, con un máximo de 8 horas.
- Después de 5 intentos fallidos seguidos, la cuenta se bloquea 10 minutos.
- Los mensajes de error del inicio de sesión no revelan si el usuario existe.
- Los secretos (`AUTH_JWT_SECRET`, `AUTH_SERVICE_KEY`) se leen de variables de entorno. El repositorio no contiene contraseñas, tokens ni claves; las pruebas generan las suyas al ejecutarse.
- Los mensajes se guardan con escritura atómica (archivo temporal y renombrado), para que el archivo no se dañe si el servidor se cae mientras guarda.

## Estructura del repositorio
 
```
chat-empresarial/
├── README.md
├── LICENSE
├── app-go/
│   ├── go.mod, go.sum
│   ├── cmd/
│   │   ├── client/main.go      # cliente de consola
│   │   └── server/main.go      # servidor de chat
│   ├── data/users.json         # usuarios del modo de prueba
│   └── internal/
│       ├── models/             # entidades User y Message, y sus validaciones
│       ├── storage/            # almacén de mensajes en JSON
│       ├── auth/               # interfaz Authenticator: MockAuth (prueba) y FastAPIAuth
│       ├── services/           # lógica del chat
│       ├── handlers/           # endpoints HTTP
│       └── apiclient/          # comunicación del cliente con el servidor y con FastAPI
├── auth-service/
│   ├── app/                    # main, config, database, security, limits, clock
│   ├── scripts/create_user.py  # alta de usuarios
│   ├── tests/test_auth.py
│   └── requirements.txt, requirements-dev.txt, pytest.ini
└── network/
    ├── addressing/             # plan de direccionamiento VLSM
    ├── configs/                # configuración de routers y switches
    ├── diagrams/
    ├── validation-plan.md
    └── test-matrixPh2.csv
```
 
## Conceptos de POO aplicados
Structs para las entidades: User, Message, Store, MockAuth, ChatService, Handler, Client.
Constructores que garantizan un estado válido: NewUser, NewMessage, NewStore, NewMockAuth, NewChatService.
Encapsulamiento: User y Store tienen campos no exportados y se usan mediante métodos. Message tiene campos exportados porque viaja como JSON.
Métodos con receptor por puntero cuando modifican el estado (Save, SetDisplayName).
Composición: ChatService contiene un almacén y un autenticador; Handler contiene el servicio.
Interfaces pequeñas donde separan responsabilidades: MessageStore y Authenticator. Permiten cambiar la forma de guardar o de autenticar sin tocar la lógica del chat.
Manejo explícito de errores con el tipo error, sin panic.
Concurrencia: sync.Mutex en el almacén y una goroutine en el cliente.

## Despliegue en las dos sedes (laboratorio)

En el laboratorio, el servidor de chat y FastAPI corren en una laptop de la VLAN 20 de la Sede A con IP fija (10.10.20.2 para el chat y 10.10.20.3 para FastAPI, máscara 255.255.255.240, puerta de enlace 10.10.20.14). Los clientes se conectan en la VLAN 10 de cualquiera de las dos sedes y reciben su IP por DHCP:

```
.\client.exe -host 10.10.20.2 -port 8080 -auth-url http://10.10.20.3:8000
```

La configuración de los routers y switches del laboratorio viene del kit de infraestructura compartido del curso (v5.1) y no se publica porque contiene contraseñas. La topología implementada está en `network/diagrams/Implemented-Topology-Lab.png`.

## Análisis estadístico

La carpeta `research/` contiene los scripts para medir los tiempos de respuesta (`medir_tiempos.ps1` y `medir_tiempos.sh`), exportar el registro de uso (`exportar_registros.py`) y analizar los datos (`analisis.py`), el conjunto de datos medido (`research/data/piloto_local.csv`) y sus resultados (`research/results/`). Las instrucciones están en `research/README.md`.

## Documentos

- Presentación de la defensa: `docs/G6_Defense_Presentation.pdf`
- Informe estadístico: `docs/Informe_Estadistica_Chat_Empresarial_G6.pdf`
- Informe final del proyecto: `docs/G6_Final_Report.docx`

## Video
https://drive.google.com/file/d/1Yzkld3M9PBMLDh9iN60PnWhdQPSzVp1O/view
https://drive.google.com/file/d/1ZV4PqNrcFLGNOaluqNKmE9oRu0QNwYyP/view?usp=sharing

## Limitaciones
 
| Limitación | Causa | Impacto |
|---|---|---|
| No se pueden modificar ni eliminar mensajes | Quedó fuera del alcance definido: un chat empresarial conserva los mensajes como registro | El usuario no puede corregir un mensaje enviado |
| No hay chats de grupo ni envío de archivos | Fuera del alcance de esta fase | Solo conversaciones de texto entre dos personas |
| Los usuarios se crean solo con `create_user.py` | Se decidió que el alta la haga un administrador, no el propio empleado | No existe registro desde la aplicación |
| Comunicación HTTP sin cifrar (sin TLS) | Pensado para el entorno de laboratorio | Los datos viajan en texto claro dentro de la red; en producción se debe usar HTTPS |
| Los mensajes nuevos llegan cada 3 segundos | Se usa consulta periódica en lugar de WebSockets | Hay hasta 3 s de retraso y peticiones constantes al servidor |
| Los mensajes se guardan en un único archivo JSON | Suficiente para el prototipo | No escala a un volumen grande de mensajes |
| El límite de peticiones de FastAPI se guarda en memoria | Implementación simple | Se reinicia si se reinicia el servicio |
| RF-05 registra solo los accesos | `usage_log` guarda inicios, intentos fallidos y cierres de sesión | No hay estadísticas de mensajes por usuario |

## Autores y contribuciones
## Darwin Alcarraz: 
Diseño la interfaz Authenticator (internal/auth/) y sus dos implementaciones: MockAuth en modo test y FastAPIAuth en modo servicio.
Implementé el servicio de autenticación en FastAPI (auth-service/): login/logout, validar token, passwords Argon2id, tokens JWT, bloqueo por intentos fallidos, limitar peticiones, registro de uso y alta de usuarios (create_user.py).
Hice la integración del cliente y servidor en Go con FastAPI, y gestionar el caso no-disponible (503).
Hice las variables de entorno con secretos para no dejarlos en el repo.
Escribí las pruebas de auth en Go y pruebas de FastAPI con pytest.
## José Almeida: 
Estandarizó las entidades del sistema (internal/models/): structs User y Message, constructores con validación, encapsulación y acceso por métodos.
Implementó el almacenamiento de mensajes (internal/storage/): interfaz MessageStore, struct Store con sync.Mutex, persistencia JSON y escritura atómica.
Implementó la lógica del chat (internal/services/): ChatService por composición, envío de mensajes, mensajes nuevos e historial paginado.
Implementó el programa principal del servidor (cmd/server/) con sus parámetros configurables.
Escribió las pruebas de models, storage y services, y escribió este README.
## Cayetano Córdova: 
Implemento el cliente en Go (cmd/client/): menú de consola, argumentos -host, -port, -auth-url, consulta de mensajes nuevos con goroutine, lectura oculta de contraseña, errores de conexión y sesión finalizada.
Implementé la comunicación del cliente (internal/apiclient/): struct Client, peticiones HTTP json, tipo APIError y errores de conexión.
Desarrollé los endpoints HTTP del servidor (internal/handlers/): validación de token en cada endpoint, lectura de parámetros y traducción de errores a código HTTP.
Escribí las pruebas para apiclient y handlers.
## Créditos, licencia y uso de inteligencia artificial
Licencia: MIT (ver LICENSE).
Referencias del análisis del problema: Chui et al. (2012), McKinsey Global Institute; Guthkelch (2025), The HR Director (detalle en el documento de docs/).
Uso de IA: Se utilizó Claude (Anthropic) como asistente de apoyo, principalmente para organizar el trabajo y la estructura de los documentos, proponer la estructura de carpetas, consultar y explicar conceptos que no conocíamos (Go, redes y configuración), y sugerir y revisar partes del código y del contenido de los documentos. El equipo eligió el problema, definió los requisitos y el diseño, integró los componentes, configuró y probó el sistema, ejecutó las pruebas automáticas y manuales con el servidor y varios clientes, y revisó y aprobó todo el código y los documentos antes de entregarlos.