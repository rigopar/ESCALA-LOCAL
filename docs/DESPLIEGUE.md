# Despliegue de la demo de Escala (Sprint 2)

La demo queda en dos URL públicas con HTTPS, las dos en **Vercel** y sin costo:

- **API** (FastAPI + OpenCV): proyecto `escala-api`, con *Root Directory* `backend`.
- **Frontend** (React + Vite): proyecto `escala-demo`, con *Root Directory* `frontend`.

```mermaid
flowchart LR
    U[Productor con el celular] -->|abre| F[Frontend React en Vercel]
    F -->|POST /api/analizar con la foto| A[API FastAPI en Vercel Functions]
    A -->|porcentaje, nivel e imagen resaltada| F
```

## Por qué no se usó Hugging Face

El plan original ponía la API en un Space de Hugging Face. En octubre de 2026 los Spaces con
Docker (y Gradio) ya no se pueden crear con una cuenta gratuita: la pantalla de creación los marca
como de pago y piden una suscripción PRO ([discusión en el foro de Hugging Face](https://discuss.huggingface.co/t/docker-sdk-now-marked-as-paid-when-creating-a-new-space/177580)).
Vercel corre FastAPI directamente (detecta `backend/main.py` y la variable `app`), así que la API
se despliega sin cambiar su código. Si en el futuro se entrena el modelo YOLO, el paquete de PyTorch
probablemente no cabe en una función de Vercel; en ese momento habrá que revisar otro servidor.

## Qué hay de nuevo en el repositorio

| Archivo | Para qué sirve |
|---|---|
| `backend/main.py` | CORS configurable con `ESCALA_CORS_ORIGINS` (pendiente RIE-17). Sin la variable se comporta igual que antes. |
| `backend/.vercelignore` | Deja fuera de la función el dataset y los archivos de entrenamiento. |
| `frontend/src/App.tsx` | Antes de enviar, reduce las fotos de más de 3.5 MB a 1600 px en JPEG. Vercel rechaza peticiones de más de 4.5 MB y una foto de celular suele pesar más. La API ya reduce todo a 800 px, así que el resultado no cambia. |
| `frontend/.env.example` | Muestra la variable `VITE_API_URL`. |
| `scripts/prueba_demo.py` | Prueba de humo de la API, local o pública. Solo usa Python estándar. |
| `.github/workflows/ci.yml` | CI: revisa la sintaxis de Python, corre la prueba de humo y compila el frontend. |

## Paso 1. Entrar a Vercel desde la terminal

Esta ruta no depende de que el repositorio esté en tu cuenta de GitHub. Hace falta Node.js, que el
proyecto ya usa. En una terminal, desde la carpeta `backend` del proyecto:

```
npx vercel login
```

Elige la forma de entrar (GitHub o correo) y confirma en el navegador.

## Paso 2. Desplegar la API

Desde la carpeta `backend`:

```
npx vercel --prod
```

Responde así a las preguntas: *Set up and deploy* → `Y`; *scope* → tu cuenta; *Link to existing
project* → `N`; *project name* → `escala-api`; *directory* → Enter (`./`). Si pregunta por cambiar
ajustes, responde `N`. Al terminar muestra la URL de producción, por ejemplo
`https://escala-api.vercel.app`.

Comprueba en el navegador `https://<url-de-la-api>/api/salud`: debe responder
`{"estado":"ok","analizador":"opencv","modelo_yolo_listo":false}`. Después, desde la raíz del proyecto:

```
python scripts/prueba_demo.py https://<url-de-la-api>
```

Debe terminar con «todo bien». La primera petición puede tardar unos segundos (arranque en frío).

## Paso 3. Desplegar el frontend

Desde la carpeta `frontend`, primero se guarda la URL de la API y luego se despliega:

```
npx vercel env add VITE_API_URL production
npx vercel --prod
```

Cuando pida el valor, pega la URL de la API **sin diagonal al final**. En el despliegue responde
`escala-demo` como nombre del proyecto; Vercel detecta Vite solo (comando `npm run build`, salida
`dist`). Abre la URL que muestra y haz un análisis completo con una foto.

## Paso 4. Cerrar el CORS

Con la URL del frontend ya conocida, desde la carpeta `backend`:

```
npx vercel env add ESCALA_CORS_ORIGINS production
npx vercel --prod
```

Pega la URL del frontend (por ejemplo `https://escala-demo.vercel.app`). Vuelve a abrir el frontend
y repite el análisis: debe seguir funcionando. Si el navegador marca un error de CORS, el valor no
coincide con la URL (revisa `http` contra `https` y que no haya una diagonal al final).

> **Si Vercel pide iniciar sesión para ver la URL**, entra al proyecto, abre *Settings → Deployment
> Protection* y desactiva *Vercel Authentication* para producción.

> **Despliegue desde GitHub (opcional).** Si Rafael instala la app de Vercel en el repositorio, se
> pueden importar los dos proyectos desde <https://vercel.com/new> con los mismos *Root Directory*
> y las mismas variables, y cada `git push` a `main` los despliega solo.

## Qué probar antes de dar la tarea por terminada

- [ ] El frontend abre desde el celular y desde la computadora, con HTTPS.
- [ ] Se sube una foto de aguacate y otra de jitomate y se obtiene porcentaje, nivel e imagen resaltada.
- [ ] Una foto de más de 4.5 MB se analiza bien (el frontend la reduce antes de enviarla).
- [ ] Una imagen mayor de 10 MB muestra el error de tamaño.
- [ ] Un archivo que no es imagen muestra el error de formato.
- [ ] `scripts/prueba_demo.py` contra la URL pública termina con «todo bien».
- [ ] Un origen distinto al del frontend es rechazado por el CORS.
- [ ] Los registros de los despliegues en Vercel no muestran errores.

## Evidencia para el tablero

1. URL pública del frontend y URL de `/api/salud`.
2. Captura del flujo completo: foto, análisis y resultado.
3. Captura de los dos despliegues en estado *Ready* en Vercel.
4. Salida de `scripts/prueba_demo.py` contra la URL pública.
5. Este diagrama de arquitectura.
6. Enlace al Pull Request con los archivos de esta carpeta.

## Cosas que conviene saber

- **Sin modelo entrenado.** En el repositorio no hay `models/best.pt`, así que la demo usa el analizador OpenCV (`modelo_yolo_listo` sale `false`).
- **Sin base de datos.** El historial parte de datos de demostración y los análisis nuevos viven solo en la memoria del navegador. Supabase y el inicio de sesión llegan en sprints siguientes.
- **`VITE_API_URL` se integra al compilar.** Si cambia la URL de la API, hay que volver a desplegar el frontend.
- **Nada de claves en el código.** Las variables se guardan en Vercel, no en el repositorio.
- **Plan gratuito de Vercel (Hobby).** Es para uso no comercial, lo que cubre un proyecto escolar.
