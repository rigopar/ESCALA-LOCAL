# ESCALA

Aplicación web para medir el daño superficial de jitomate y aguacate a partir de
fotografías (segmentación con YOLO-seg / OpenCV) y llevar el historial de análisis
del laboratorio.

Funciona como **servidor local**: una laptop con Windows tiene la base de datos, la
API y la página; las demás laptops de la misma red entran desde el navegador. No se
usan servicios en la nube (ni Vercel ni Supabase). Solo Telegram y el correo de
recuperación de contraseña, ambos opcionales, usan internet.

| Pieza | Dónde corre |
|---|---|
| Página (React) y API (FastAPI) | Un solo servidor en el puerto 8000 de la laptop servidor |
| Base de datos | PostgreSQL local (servicio de Windows), base `escala`, visible en pgAdmin 4 |
| Imágenes de análisis y fotos de perfil | Carpeta `datos_locales/archivos` de la laptop servidor |
| Segmentación YOLO / OpenCV | Dentro de la API, con los modelos `backend/models/*.onnx` |
| Telegram (opcional) | Modo *polling*: la API consulta a Telegram por internet; no requiere webhook ni dominio |
| Correo SMTP (opcional) | Envío de enlaces para recuperar la contraseña |

---

## Guía de instalación del servidor

Se hace **una sola vez** en la laptop que será el servidor. Toma unos 20 minutos.

### 1. Requisitos

Instala en la laptop servidor (Windows 10 u 11):

| Programa | Versión | Notas |
|---|---|---|
| [PostgreSQL](https://www.postgresql.org/download/windows/) | 16 o más reciente | El instalador incluye **pgAdmin 4**. Anota la contraseña que elijas para el usuario `postgres`: se pide en el paso 3. Deja el puerto 5432. |
| [Python](https://www.python.org/downloads/windows/) | **3.11 a 3.14** | **No uses 3.15**: la segmentación YOLO (onnxruntime) aún no funciona con esa versión. En el instalador deja marcado *py launcher*. |
| [Node.js](https://nodejs.org/) | LTS | Solo se usa para compilar la página. |
| [Git](https://git-scm.com/download/win) | Cualquiera | Opcional: también puedes descargar el proyecto como ZIP. |

Durante la instalación se necesita internet para descargar las dependencias.

### 2. Descargar el proyecto

Abre PowerShell y clona el repositorio en una carpeta sin espacios, por ejemplo `C:\ESCALA`:

```powershell
git clone https://github.com/rigopar/ESCALA-LOCAL.git C:\ESCALA
```

Sin Git: en GitHub usa **Code → Download ZIP** y descomprímelo en `C:\ESCALA`.

### 3. Configurar el servidor

En la carpeta del proyecto, da doble clic en **`configurar_servidor_local.bat`**. Hace lo siguiente:

1. Crea el entorno de Python (`.venv`) e instala las dependencias del backend y del frontend.
2. Pide la contraseña del usuario `postgres` (la del paso 1). Con ella crea el usuario
   de base de datos `escala` con una contraseña aleatoria, crea la base `escala` y sus
   tablas ([backend/schema_local.sql](backend/schema_local.sql)).
3. Crea `backend/.env` a partir de [backend/.env.example](backend/.env.example), con la
   conexión a la base y una clave de sesión (`JWT_SECRETO`) aleatoria.
4. Compila la página (`frontend/dist`).
5. Crea el acceso directo **Escala** en el escritorio.

Puedes volver a ejecutarlo sin perder datos.

### 4. Crear la cuenta de administrador

No hay registro público: el administrador crea las cuentas desde la aplicación.
Para crear el primer administrador, abre PowerShell en la carpeta del proyecto:

```powershell
cd backend
..\.venv\Scripts\python.exe crear_admin.py --correo admin@escala.local --nombre "Administrador"
```

Te pide la contraseña (no se ve al escribirla). El mismo comando sirve después para
restablecer la contraseña del administrador si se olvida.

> **¿Vienes de otro servidor?** En lugar de este paso, restaura un respaldo
> (ver [Mover el servidor a otra laptop](#mover-el-servidor-a-otra-laptop)): trae
> los usuarios, el administrador, los análisis y las imágenes.

### 5. Telegram y correo (opcional)

Edita `backend/.env` con el Bloc de notas:

- **Telegram** (vincular la cuenta desde *Mi perfil* y recuperar la contraseña por el bot):
  crea un bot con [@BotFather](https://t.me/BotFather) y pega su token en
  `TELEGRAM_BOT_TOKEN`. Deja `TELEGRAM_MODO=polling`.
- **Correo de recuperación de contraseña:** completa las variables `SMTP_*`. Con Gmail
  se usa una [contraseña de aplicación](https://myaccount.google.com/apppasswords).

Si los dejas vacíos, la aplicación funciona igual, solo sin esas funciones.

> `backend/.env` contiene claves: no lo subas al repositorio (ya está en `.gitignore`)
> ni lo compartas por chat.

### 6. Probar

Doble clic en el acceso directo **Escala** del escritorio. Enciende PostgreSQL si
estuviera apagado, arranca el servidor en una ventana minimizada
**«ESCALA - servidor»** y abre <http://localhost:8000>. Entra con la cuenta de
administrador.

### 7. Abrir el servidor a la red local

Doble clic en **`configurar_red_local.bat`** y acepta el permiso de administrador:

- Marca la red actual (Wi-Fi) como **Privada** y abre el puerto **8000** en el
  firewall, solo para redes privadas.
- Evita que la laptop se suspenda mientras está conectada a la corriente, también
  al cerrar la tapa.
- Registra la tarea **Escala - servidor**, que enciende Escala al iniciar sesión en
  Windows, sin abrir el navegador.
- Registra la tarea **Escala - respaldo diario** (14:00).
- Pone el nombre de la laptop en `FRONTEND_URL` de `backend/.env`, para que los
  enlaces de los correos funcionen desde las otras laptops.
- Crea la carpeta `para_clientes` con accesos `.url` para las laptops cliente.

Al terminar muestra la dirección del servidor, por ejemplo `http://NOMBRE-LAPTOP:8000`
y `http://192.168.1.20:8000`.

---

## Uso diario

**Encender:** Escala arranca solo al iniciar sesión en Windows (unos 30 segundos
después). También puedes usar el acceso directo **Escala**. Mientras exista la
ventana minimizada **«ESCALA - servidor»**, el servidor está encendido.

**Apagar:** cierra la ventana «ESCALA - servidor».

La laptop servidor debe estar encendida, con la sesión de Windows iniciada y
conectada a la red.

### Laptops cliente

No se instala nada en ellas.

1. Conéctalas a la **misma red** que la laptop servidor.
2. Abre en cualquier navegador `http://NOMBRE-LAPTOP:8000`. Si el nombre no responde,
   usa la IP del servidor, por ejemplo `http://192.168.1.20:8000`. También puedes copiar
   a su escritorio el acceso `Escala.url` de la carpeta `para_clientes`.
3. Entra con una cuenta creada por el administrador en **Accesos**.

Recomendado: en el módem o router, reserva la IP de la laptop servidor (reserva DHCP)
para que no cambie.

### Cuentas de usuario

El administrador entra a **Accesos → Usuarios** y crea cada cuenta con nombre, correo
y contraseña; la persona entra de inmediato. Desde ahí también cambia contraseñas y
activa o desactiva cuentas.

### Cambiar de red

El servidor funciona en cualquier red, siempre que la laptop servidor y las laptops
cliente estén **conectadas a la misma red**. Al llegar a una red nueva (por ejemplo,
de la casa a la institución):

1. En la laptop servidor ejecuta otra vez **`configurar_red_local.bat`**. Marca la red
   nueva como Privada y muestra la dirección nueva. Las redes ya configuradas se recuerdan.
2. La IP cambia según la red; la dirección con el nombre de la laptop suele seguir
   funcionando.

Muchas redes institucionales y de invitados **aíslan a los equipos entre sí**: hay
internet, pero las laptops no se ven. Si las laptops cliente no pueden entrar, usa el
**hotspot de un celular** o un router propio para todas las laptops, o pide al área de
sistemas que permita conexiones al puerto 8000 de la laptop servidor.

---

## Respaldos

La tarea diaria ejecuta [scripts/respaldar_escala.ps1](scripts/respaldar_escala.ps1).
También puedes ejecutarlo a mano:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\respaldar_escala.ps1
```

Cada respaldo queda en `respaldos\AAAA-MM-DD_HHmm` con la base de datos
(`escala.dump`) y las imágenes (`datos_locales.zip`). Se conservan los 14 más
recientes. Copia de vez en cuando la carpeta `respaldos` a una USB.

**Restaurar:** cierra «ESCALA - servidor» y da doble clic en **`restaurar_respaldo.bat`**.
Usa el respaldo más reciente de `respaldos` y **reemplaza** la base de datos y las
imágenes del equipo. Pide escribir `SI` para confirmar.

## Mover el servidor a otra laptop

1. En la laptop anterior, cierra «ESCALA - servidor» y haz un respaldo (ver arriba).
2. En la laptop nueva, sigue los pasos 1 a 3 de la guía de instalación.
3. Copia a la laptop nueva:
   - la carpeta del respaldo dentro de `respaldos\`;
   - `backend/.env` de la laptop anterior, **por USB**. Conserva el token de Telegram y
     el correo. Cópialo **antes** del paso 3 de la guía, o vuelve a ejecutar
     `configurar_servidor_local.bat` después de copiarlo, para que se actualice la
     conexión a la base.
4. Ejecuta **`restaurar_respaldo.bat`** y luego **`configurar_red_local.bat`**.
5. **Solo una laptop puede tener Escala encendido con el mismo bot de Telegram.** En la
   laptop anterior ya no abras el acceso directo; entra como cliente.

## Actualizar a una versión nueva

1. Cierra «ESCALA - servidor».
2. Descarga los cambios y vuelve a preparar y compilar:

   ```powershell
   git pull
   .\preparar.bat
   npm --prefix frontend run build:local
   ```

3. Abre Escala con el acceso directo. En las laptops cliente recarga con **Ctrl + F5**.

## Solución de problemas

| Problema | Solución |
|---|---|
| `configurar_servidor_local.bat` falla al instalar `onnxruntime` | Python 3.15 no es compatible. Instala Python 3.14 o 3.13 y vuelve a ejecutarlo: el entorno se recrea solo. |
| «No se encontró el servicio de PostgreSQL» | Instala PostgreSQL, o enciende el servicio `postgresql-x64-NN` en *Servicios* de Windows. |
| Las laptops cliente no cargan la página | Revisa que «ESCALA - servidor» esté abierta, que estén en la misma red y vuelve a ejecutar `configurar_red_local.bat`. Prueba con la IP en lugar del nombre. Si sigue sin cargar, la red aísla a los equipos (ver *Cambiar de red*). |
| La dirección con IP dejó de funcionar | La IP cambió: `configurar_red_local.bat` muestra la nueva. Reserva la IP en el router. |
| Telegram no responde | Hay otro equipo con Escala encendido usando el mismo bot: apágalo. |
| Se olvidó la contraseña del administrador | `cd backend` y `..\.venv\Scripts\python.exe crear_admin.py --correo admin@escala.local` |
| La ventana «ESCALA - servidor» se cierra o muestra un error | Ábrela de nuevo desde PowerShell para leer el mensaje: `cd backend` y `..\.venv\Scripts\python.exe servir.py` |

---

## Desarrollo

Requisitos: los mismos de la guía de instalación, con la base de datos ya configurada
(paso 3).

```powershell
.\preparar.bat     # entorno de Python y dependencias (la primera vez o si cambian)
.\iniciar.bat      # API con recarga automática y frontend de Vite
.\compilar.bat     # revisa la sintaxis del backend y compila el frontend
```

`iniciar.bat` abre dos terminales: la página en <http://localhost:5173> y la API en
<http://localhost:8000/api/salud>. Las pruebas del backend se ejecutan con
`..\.venv\Scripts\python.exe -m pytest` desde `backend` (requiere `requirements-dev.txt`).

Para producir la página que entrega el servidor local se usa
`npm --prefix frontend run build:local`, que toma la configuración de
`frontend/.env.servidor` (la API en el mismo origen).

La API escucha en IPv4 e IPv6 ([backend/servir.py](backend/servir.py)) porque Windows
resuelve el nombre del equipo primero a IPv6. Las imágenes se sirven con enlaces
firmados de corta duración desde `/api/archivos/...`
([backend/storage.py](backend/storage.py)).

### Reglas del análisis

Jitomate y aguacate con cáscara requieren dos vistas; aguacate con pulpa requiere una.
Cada análisis nuevo requiere un tratamiento, la temperatura de la foto en °C y los días
de almacenamiento; los tratamientos son compartidos y se administran desde la interfaz.
El daño se mide dentro del contorno de cada fruto; con dos vistas, el porcentaje global
promedia ambas mediciones y cada vista aporta la mitad. Confirma que las vistas muestran
lados complementarios para no contar dos veces una zona superpuesta. El editor manual
permite corregir el contorno y las zonas dañadas de cada vista y vuelve a calcular las
áreas y el porcentaje antes de guardar. La medición física solo está disponible cuando
se proporciona una referencia de longitud conocida y su medida en píxeles.

### Segmentación YOLO-seg

Con `ESCALA_ANALYZER=auto` (valor de [backend/.env.example](backend/.env.example)) la API
usa los modelos `backend/models/aguacate.onnx` y `jitomate.onnx`, y OpenCV si fallan.
Para entrenar o actualizar los modelos consulta
[backend/YOLO_SEGMENTATION.md](backend/YOLO_SEGMENTATION.md).
