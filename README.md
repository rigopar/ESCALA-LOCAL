# ESCALA

## Servidor local (PostgreSQL + acceso directo)

La aplicación corre completa en este equipo; solo los servicios externos (Telegram y el
correo SMTP) usan internet. Ya no se usan Vercel ni Supabase.

| Pieza | Dónde corre |
|---|---|
| Página (React) y API (FastAPI) | Un solo servidor en el puerto 8000 (<http://localhost:8000> y, en la red local, `http://<equipo>:8000`) |
| Base de datos | PostgreSQL local (servicio de Windows), base `escala`, visible en pgAdmin 4 |
| Imágenes de análisis y fotos de perfil | Carpeta `datos_locales/archivos` (enlaces firmados por la API) |
| Segmentación YOLO / OpenCV | Dentro de la API, con los modelos `backend/models/*.onnx` |
| Telegram | Modo *polling*: la API consulta a Telegram por internet; no requiere webhook ni túnel |
| Correo SMTP (recuperar contraseña) | Por internet, como antes |

**Configurar (una sola vez):** con PostgreSQL y pgAdmin 4 instalados, ejecuta
`configurar_servidor_local.bat`. Pide la contraseña del usuario `postgres` (la que
elegiste al instalar PostgreSQL), crea la base `escala` con el usuario `escala`,
aplica [backend/schema_local.sql](backend/schema_local.sql), actualiza
`backend/.env` (guarda antes una copia en `backend/.env.respaldo-supabase`),
compila la página y crea el acceso directo **Escala** en el escritorio.

**Usar:** doble clic en el acceso directo. Enciende PostgreSQL si estuviera apagado,
arranca el servidor en una ventana minimizada «ESCALA - servidor» y abre el navegador.
Para apagar Escala, cierra esa ventana. Si cambias el código del frontend, vuelve a
compilar con `npm --prefix frontend run build:local`.

**Cuentas:** no hay registro público ni verificación de correo. El administrador entra
y en *Accesos → Usuarios* crea las cuentas (entran de inmediato), cambia
contraseñas y activa o desactiva cuentas. Para crear o restablecer un administrador
desde la terminal: `cd backend` y `..\.venv\Scripts\python.exe crear_admin.py --correo admin@escala.local`
(pide la contraseña).

## Servidor para la red local (otras laptops)

Esta laptop es el servidor; las demás solo usan el navegador (no se instala nada en
ellas ni se conectan a PostgreSQL: todo pasa por la API).

**Configurar el servidor (una sola vez):** ejecuta `configurar_red_local.bat` y acepta
el permiso de administrador. Marca la red Wi-Fi como *Privada*, abre el puerto 8000 en
el firewall solo para redes privadas, evita que el equipo se suspenda conectado a la
corriente (también al cerrar la tapa), registra la tarea **Escala - servidor** (enciende
Escala al iniciar sesión, sin abrir el navegador), la tarea **Escala - respaldo diario**
y crea la carpeta `para_clientes` con los accesos `.url`.

La API escucha en IPv4 e IPv6 ([backend/servir.py](backend/servir.py)), porque Windows
resuelve el nombre del equipo primero a IPv6.

**Laptops cliente:** conectadas a la **misma red Wi-Fi**, abren en cualquier navegador
`http://<nombre-del-equipo>:8000` (o la IP del servidor, p. ej. `http://192.168.1.7:8000`),
o el acceso `Escala.url` copiado de `para_clientes`. Entran con las cuentas creadas en
*Accesos*. Recomendado: en el módem/router, reservar la IP del servidor (reserva DHCP)
para que no cambie.

`FRONTEND_URL` en `backend/.env` debe ser `http://<nombre-del-equipo>:8000` para que los
enlaces de los correos de recuperación funcionen desde las otras laptops.

**Pasar el servidor a otra laptop:**

1. En la laptop servidor instala PostgreSQL (con pgAdmin 4), Python 3.12–3.14 (con el
   lanzador `py`) y Node.js LTS.
2. Copia la carpeta del proyecto (sin `.venv` ni `node_modules`) con el respaldo más
   reciente dentro de `respaldos`. Incluye `backend/.env` (tiene claves: pásalo por USB).
3. Ejecuta, en orden: `configurar_servidor_local.bat` → `restaurar_respaldo.bat` →
   `configurar_red_local.bat`.
4. Solo un equipo puede tener Escala encendido con el mismo bot de Telegram: en la
   laptop anterior ya no lo abras.

**Respaldos:** `scripts/respaldar_escala.ps1` guarda en `respaldos\AAAA-MM-DD_HHmm` la
base (`escala.dump`, formato de `pg_dump -Fc`) y las imágenes (`datos_locales.zip`); se
conservan los 14 más recientes. Conviene copiarlos de vez en cuando a una USB.
Restaurar la base: `pg_restore -U postgres -d escala --clean --if-exists escala.dump`.

## Desarrollo

### Requisitos

- Windows
- Python instalado con el comando `py`
- Node.js y npm

## Preparar el proyecto

Desde PowerShell, ubicado en esta carpeta, ejecutar:

```powershell
.\preparar.bat
```

Este comando crea el entorno virtual e instala dependencias del backend y frontend. Solo hace falta ejecutarlo la primera vez o cuando cambien las dependencias.

## Compilar

```powershell
.\compilar.bat
```

Comprueba la sintaxis del backend y genera la compilacion de produccion del frontend en `frontend\dist`.

## Ejecutar para desarrollo

```powershell
.\iniciar.bat
```

Se abren dos terminales: una para la API y otra para el frontend. Abrir <http://localhost:5173> en el navegador. La API responde en <http://localhost:8000/api/salud>.

La aplicación conserva sus pantallas de autenticación y análisis. Jitomate y
aguacate con cáscara requieren dos vistas; aguacate con pulpa requiere una.
El endpoint de análisis actual usa OpenCV por defecto y admite YOLO-seg si se
configura un modelo entrenado.

El historial de análisis, las imágenes originales y las máscaras se guardan en
Supabase y las imágenes usan un bucket privado. El navegador conserva una copia
local por usuario para consulta inmediata. El backend firma enlaces de lectura
de corta duración y valida el propietario del análisis. La extensión aditiva
del esquema está en [backend/storage_analysis.sql](backend/storage_analysis.sql);
no altera las tablas existentes `usuarios`, `analisis` ni `tokens_recuperacion`.
Para una base ya existente, ejecuta también
[backend/migracion_tratamientos_metadatos.sql](backend/migracion_tratamientos_metadatos.sql)
en el SQL Editor de Supabase. El campo y las rutas de celular se conservan solo
por compatibilidad con datos existentes; ejecuta
[backend/migracion_celular.sql](backend/migracion_celular.sql) antes de desplegar
la API en una base que aún no tenga esas columnas. Para habilitar la verificación
de cuenta y los códigos de acceso de Telegram, configura
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET` y `TELEGRAM_WEBHOOK_URL` solo en
el backend; vincula primero el bot desde el perfil. El webhook requiere una URL HTTPS
pública. Desde el perfil puedes verificar Telegram; luego se puede usar un código
enviado al bot para iniciar sesión o restablecer la contraseña. La confirmación del
correo electrónico sigue siendo independiente.
En una base existente ejecuta
[backend/migracion_telegram.sql](backend/migracion_telegram.sql). Consulta
[docs/DESPLIEGUE.md](docs/DESPLIEGUE.md) para registrar el webhook. Las instalaciones
nuevas incluyen las tablas y columnas en [backend/schema.sql](backend/schema.sql).
Cada análisis nuevo requiere
un tratamiento, la temperatura de la foto en °C y los días de almacenamiento;
las opciones de tratamiento son compartidas y se administran desde la interfaz.
La medición física solo está disponible cuando se proporciona una referencia
con longitud conocida y su medida en píxeles. Las dos vistas son una estimación
de superficie visible; confirma que muestran lados complementarios para evitar
contar una zona superpuesta dos veces. El editor manual conserva y permite
corregir el contorno de cada vista y las zonas dañadas; vuelve a calcular las
áreas y el porcentaje antes de pedir confirmación para guardar los cambios.
El daño se mide dentro del contorno de cada fruto; con dos vistas, el
porcentaje global promedia ambas mediciones y cada vista aporta la mitad.

Para acceso privado a imágenes configura `SUPABASE_URL` y
`SUPABASE_SERVICE_ROLE_KEY` en `backend/.env`; la clave de servicio no debe
colocarse en el frontend. El nombre del bucket por defecto es
`escala-analisis`.

Para recuperación de contraseña configura `FRONTEND_URL`, `RECUPERACION_MINUTOS`
y las variables `SMTP_*` del archivo `backend/.env.example`. Si SMTP no está
configurado, el sistema no envía el correo y no imprime el enlace ni el token.

## YOLO-seg opcional

La API usa OpenCV por defecto. La integración YOLO-seg requiere un modelo
entrenado con máscaras anotadas del fruto y sus daños; no se incluyen dataset ni
pesos de modelo. Consulta [backend/YOLO_SEGMENTATION.md](backend/YOLO_SEGMENTATION.md)
para preparar imágenes y etiquetas, entrenar el modelo y activarlo en la API.
