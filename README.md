# ESCALA

## Requisitos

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
