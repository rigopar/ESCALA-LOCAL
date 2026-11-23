# Despliegue de la demo de Escala (Sprint 2)

La demo queda en dos URL públicas con HTTPS, las dos en **Vercel** y sin costo:

- **API** (FastAPI + OpenCV + autenticación): proyecto `escala-api`, carpeta `backend`.
- **Frontend** (React + Vite): proyecto `escala-demo`, carpeta `frontend`.

La base de datos es PostgreSQL en **Supabase** y no se despliega aquí: la API se conecta con la variable `DATABASE_URL`.

```mermaid
flowchart LR
    U[Productor con el celular] -->|abre| F[Frontend React en Vercel]
    F -->|login, registro y POST /api/analizar| A[API FastAPI en Vercel Functions]
    A -->|usuarios y análisis| D[(Supabase PostgreSQL)]
    A -->|porcentaje, nivel e imagen resaltada| F
```

## Por qué no se usó Hugging Face

El plan original ponía la API en un Space de Hugging Face. En octubre de 2026 los Spaces con
Docker (y Gradio) ya no se pueden crear con una cuenta gratuita: la pantalla de creación los marca
como de pago y piden una suscripción PRO ([discusión en el foro de Hugging Face](https://discuss.huggingface.co/t/docker-sdk-now-marked-as-paid-when-creating-a-new-space/177580)).
Vercel corre FastAPI directamente (detecta `backend/main.py` y la variable `app`), así que la API
se despliega sin cambiar su estructura. Si en el futuro se entrena el modelo YOLO, el paquete de PyTorch
probablemente no cabe en una función de Vercel; en ese momento habrá que revisar otro servidor.

## Qué se agregó para el despliegue

| Archivo | Para qué sirve |
|---|---|
| `backend/main.py` | CORS configurable con `ESCALA_CORS_ORIGINS` y `ESCALA_CORS_REGEX` (RIE-17). Sin las variables se comporta como antes. |
| `backend/.vercelignore` | Deja fuera de la función el dataset y los archivos de entrenamiento. |
| `frontend/src/App.tsx` | Antes de enviar, reduce las fotos de más de 3.5 MB a 1600 px en JPEG. Vercel rechaza peticiones de más de 4.5 MB y una foto de celular suele pesar más. La API ya reduce todo a 800 px, así que el resultado no cambia. |
| `scripts/prueba_demo.py` | Prueba de humo de la API, local o pública. Solo usa Python estándar. |

## Variables de entorno

Se guardan en Vercel, nunca en el repositorio. Cada una se agrega con `npx vercel env add NOMBRE --environment production`
desde la carpeta del proyecto, y los cambios solo se aplican después de un nuevo despliegue.

**API (`escala-api`)**

| Variable | Obligatoria | Valor |
|---|---|---|
| `DATABASE_URL` | Sí | Cadena de Supabase (*Connect*). En Vercel conviene la del *Transaction pooler* (puerto 6543). Si la contraseña tiene símbolos se codifican: `@` → `%40`, `#` → `%23`, `/` → `%2F`, `:` → `%3A`. |
| `JWT_SECRETO` | Sí | Cadena aleatoria de al menos 32 caracteres, distinta a la de local: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET`, `FACEBOOK_GRAPH_VERSION` | Para Facebook Login | El secreto solo va en el backend. La versión debe coincidir con `VITE_FACEBOOK_GRAPH_VERSION`; default `v27.0`. |
| `FRONTEND_URL` | Sí | URL del frontend, sin diagonal al final. El enlace del correo de recuperación apunta aquí. |
| `GOOGLE_CLIENT_ID` | No | Client ID de OAuth de Google (público). Si está vacío, el botón "Continuar con Google" no aparece. |
| `ESCALA_REQUIERE_APROBACION` | No | `true` para que las cuentas nuevas esperen aprobación de un administrador (antes ejecutar `migracion_aprobacion_cuentas.sql`). |
| `ADMIN_CORREOS` | No | Correos extra (separados por coma) que reciben el aviso de solicitudes nuevas. |
| `ESCALA_CORS_ORIGINS` | Sí | La misma URL del frontend. Cualquier otro origen es rechazado. |
| `SMTP_HOST`, `SMTP_PUERTO`, `SMTP_USUARIO`, `SMTP_CONTRASENA`, `SMTP_REMITENTE` | Para recuperar contraseña | Sin `SMTP_HOST` el correo no se envía: solo queda escrito en los registros del servidor. |
| `TELEGRAM_BOT_TOKEN` | Para códigos Telegram | Token creado con `@BotFather`; guárdalo solo como secreto del backend. |
| `TELEGRAM_WEBHOOK_SECRET` | Para el webhook Telegram | Cadena aleatoria de 32–256 caracteres (`python -c "import secrets; print(secrets.token_urlsafe(32))"`). |
| `TELEGRAM_WEBHOOK_URL` | Para vincular el bot | URL HTTPS pública completa, por ejemplo `https://api.ejemplo.com/api/telegram/webhook`. |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET` | Para guardar análisis | Almacenamiento privado de fotos y máscaras. La clave `service_role` solo va en el backend, nunca en el frontend. El bucket por defecto es `escala-analisis` y debe ser privado. |
| `JWT_EXPIRACION_MINUTOS`, `RECUPERACION_MINUTOS` | No | Por defecto 60 y 30. |

**Frontend (`escala-demo`)**

| Variable | Obligatoria | Valor |
|---|---|---|
| `VITE_API_URL` | Sí | URL de la API, sin diagonal al final. Se integra al compilar. |
| `VITE_FACEBOOK_APP_ID`, `VITE_FACEBOOK_GRAPH_VERSION` | Para Facebook Login | El App ID es público; no pongas el App Secret en el frontend. |

Antes del primer despliegue con base de datos, las tablas deben existir en Supabase (`backend/schema.sql`
o `python backend/crear_tablas.py` con `DATABASE_URL` apuntando a Supabase). Para guardar análisis también hay que
ejecutar una vez `backend/storage_analysis.sql` en el SQL Editor de Supabase y crear el bucket privado de Storage.
Las columnas heredadas de celular siguen en el modelo/API solo por compatibilidad;
en bases existentes, ejecuta `backend/migracion_celular.sql` en Supabase antes de desplegar.
Para una base existente que habilite Facebook Login, ejecuta también
`backend/migracion_login_facebook.sql`. En Meta Developers configura Facebook Login,
el dominio del frontend y el permiso `email`; en modo desarrollo solo podrán entrar
cuentas agregadas como administradores, desarrolladores o testers de la app.
Para una base existente que habilite Telegram, ejecuta `backend/migracion_telegram.sql`;
añade el estado de verificación y la tabla de códigos OTP para Telegram.
Configura las tres variables de Telegram, despliega la API en HTTPS y desde `backend`
ejecuta `python configurar_webhook_telegram.py` para registrar el webhook con Telegram.
En desarrollo local, el backend necesita una URL HTTPS pública temporal (por ejemplo,
un túnel HTTPS) y `TELEGRAM_WEBHOOK_URL` debe apuntar a esa URL; `localhost` no es
accesible desde Telegram. No compartas el token del bot en el chat ni lo configures
en variables `VITE_*`.

## Paso 1. Entrar a Vercel desde la terminal

Hace falta Node.js, que el proyecto ya usa. En una terminal:

```
npx vercel login
```

Elige la forma de entrar y confirma en el navegador.

## Paso 2. Desplegar la API

Desde la carpeta `backend`:

```
npx vercel --prod
```

Responde así a las preguntas: *Set up and deploy* → `Y`; *scope* → tu cuenta; *Link to existing
project* → `N`; *project name* → `escala-api`; *directory* → Enter. Si pregunta por cambiar
ajustes o conectar un repositorio, responde `N`. Después agrega las variables de la tabla anterior
y vuelve a desplegar.

Comprueba en el navegador `https://<url-de-la-api>/api/salud`. Debe responder `"estado":"ok"` y, en
`base_datos`, `"estado":"conectada"` con `"tablas_faltantes":[]`. Después, desde la raíz del proyecto:

```
python scripts/prueba_demo.py https://<url-de-la-api>
```

Debe terminar con «todo bien». La primera petición puede tardar unos segundos (arranque en frío).

## Paso 3. Desplegar el frontend

Desde la carpeta `frontend`:

```
npx vercel link
npx vercel env add VITE_API_URL --environment production
npx vercel --prod
```

En `link`, el nombre del proyecto es `escala-demo`; Vercel detecta Vite solo (comando `npm run build`,
salida `dist`). Pega la URL de la API **sin diagonal al final**. Abre la URL que muestra, crea una
cuenta, inicia sesión y haz un análisis completo con una foto.

> Si el nombre `escala-demo` ya está ocupado, Vercel asigna otro dominio (por ejemplo `escala-demo-two.vercel.app`).
> Usa ese dominio en `FRONTEND_URL` y `ESCALA_CORS_ORIGINS`.

## Paso 4. Cerrar el CORS

Con la URL del frontend ya conocida, desde la carpeta `backend`:

```
npx vercel env add ESCALA_CORS_ORIGINS --environment production
npx vercel --prod
```

Pega la URL del frontend. Si el navegador marca un error de CORS, el valor no coincide con la URL
(revisa `http` contra `https` y que no haya una diagonal al final). Para comprobar que se rechazan
otros orígenes:

```
curl -s -i -X OPTIONS https://<url-de-la-api>/api/analizar -H "Origin: https://otro-sitio.com" -H "Access-Control-Request-Method: POST"
```

Debe responder `400 Disallowed CORS origin`.

> **Si Vercel pide iniciar sesión para ver la URL**, entra al proyecto, abre *Settings → Deployment
> Protection* y desactiva *Vercel Authentication* para producción.

## Cómo actualizar la demo

La demo **no se actualiza sola** al hacer `git push`: los proyectos de Vercel no están conectados a GitHub.
Con el plan gratuito (Hobby), Vercel bloquea los despliegues cuyo último commit no sea del dueño de la
cuenta («Deployment Blocked»), y casi siempre el último commit del repositorio es de otro integrante.
Por eso se despliega desde una copia de la carpeta fuera del repositorio:

1. Actualizar el código: `git switch main` y `git pull`.
2. Copiar a las carpetas de despliegue sin tocar el enlace a Vercel (carpeta `.vercel`):

```
robocopy C:\Escala\ESCALA\frontend C:\Escala\frontend /E /XD node_modules dist .vercel
robocopy C:\Escala\ESCALA\backend C:\Escala\backend /E /XD venv .venv __pycache__ node_modules .vercel
```

3. En cada copia, correr `npx vercel --prod`.

Solo una persona debe desplegar, para que las variables de Vercel sigan siendo las mismas. Si una rama
nueva agrega variables o cambia `requirements.txt`, hay que guardarlas en Vercel antes de desplegar.
Para que cada `git push` a `main` despliegue solo haría falta conectar los proyectos al repositorio, y
con el plan Hobby eso exige que el repositorio sea público o que lo conecte su dueño.

## Qué probar antes de dar un despliegue por bueno

- [ ] El frontend abre desde el celular y desde la computadora, con HTTPS.
- [ ] Se crea una cuenta, se inicia sesión y se cierra sesión.
- [ ] Se sube una foto de aguacate y otra de jitomate y se obtiene porcentaje, nivel e imagen resaltada.
- [ ] Una foto de más de 4.5 MB se analiza bien (el frontend la reduce antes de enviarla).
- [ ] Una imagen mayor de 10 MB muestra el error de tamaño.
- [ ] Un archivo que no es imagen muestra el error de formato.
- [ ] `/api/salud` muestra la base de datos conectada y sin tablas faltantes.
- [ ] `scripts/prueba_demo.py` contra la URL pública termina con «todo bien».
- [ ] Un origen distinto al del frontend es rechazado por el CORS.
- [ ] Los registros de los despliegues en Vercel no muestran errores.

## Cosas que conviene saber

- **Sin modelo entrenado.** En el repositorio no hay `models/best.pt`, así que la demo usa el analizador OpenCV (`modelo_yolo_listo` sale `false`) y el porcentaje es una estimación ilustrativa.
- **`VITE_API_URL` se integra al compilar.** Si cambia la URL de la API, hay que volver a desplegar el frontend.
- **Nada de claves en el código.** Las variables se guardan en Vercel; los archivos `.env` y `.env.local` no se suben al repositorio.
- **Si cambias `JWT_SECRETO`**, las sesiones abiertas dejan de ser válidas y los usuarios tienen que iniciar sesión de nuevo.
- **Plan gratuito de Vercel (Hobby).** Es para uso no comercial, lo que cubre un proyecto escolar.
