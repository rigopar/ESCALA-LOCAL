# Control de cambios · Proyecto Escala

Registro de los cambios solicitados al producto: qué se pidió, qué se modificó, quién lo revisó y cuándo se desplegó.
Cada cambio se hace en una rama propia, pasa por pull request y lo revisa otro integrante antes de entrar a `main` (política P-02).

| ID | Fecha | Solicitó | Implementó | PR | Estado |
|---|---|---|---|---|---|
| CC-001 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado a la demo · en revisión |
| CC-002 | 2026-11-03 | Docente (vía Omar) | Omar con Claude | #17 | Desplegado a la demo |
| CC-003 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado a la demo · pendiente probar con fotos reales |
| CC-004 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado a la demo |
| CC-005 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado a la demo · mejorado en CC-006 |
| CC-006 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado a la demo |
| CC-007 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado a la demo |
| CC-008 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado a la demo |
| CC-009 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado a la demo |
| CC-010 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado |
| CC-011 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado |
| CC-012 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado |
| CC-013 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado |
| CC-014 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | Desplegado |
| CC-015 | 2026-11-03 | Carlos (PR #18) y Omar con Claude | #17 | Desplegado |
| CC-016 | 2026-11-05 | Equipo (vía Omar) | Omar con Claude | #17 | Pendiente de despliegue |
| CC-017 | 2026-11-05 | Equipo (vía Omar) | Omar con Claude | #17 | Pendiente de despliegue |
| CC-018 | 2026-11-12 | Equipo (vía Germán) | Germán con Claude | — (directo a `main`) | En `main` · pendiente de revisión y despliegue |
| CC-019 | 2026-11-13 | Equipo (vía Germán) | Germán con Claude | Pendiente | En rama `feature/etiqueta-resultados-tratamientos` · SQL ya ejecutado en Supabase (2026-11-13) |
| CC-020 | 2026-11-13 | Equipo (vía Germán) | Germán con Claude | Pendiente | En rama `feature/etiqueta-resultados-tratamientos` · sin cambios en la base de datos |
| CC-021 | 2026-11-14 | Equipo (vía Germán) | Germán con Claude | Pendiente | En rama `feature/etiqueta-resultados-tratamientos` · solo frontend |
| CC-022 | 2026-11-19 | Equipo | Omar con Claude | Pendiente | En rama `feature/login-google` · sin cambios en la base de datos |
| CC-023 | 2026-11-19 | Equipo | Omar con Claude | Pendiente | Aprobación de cuentas por un administrador · requiere migración SQL |
| CC-024 | 2026-11-20 | Equipo | Omar con Claude | Pendiente | Archivo del laboratorio, revocar acceso y fondo de acceso · sin cambios en la base de datos |

## CC-001 · Ajustes de interfaz: contraseña, historial y estadísticas

**Rama:** `feature/ajustes-ui` · **Commit:** `d9330e1`

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | La contraseña exige 8 caracteres, mayúscula, minúscula y número; los requisitos se marcan en vivo | Frontend (`auth/validacion.ts`) y backend (`schemas.py`) | Contraseñas más seguras; la API aplica la misma regla que la pantalla |
| 2 | Botón Mostrar/Ocultar en todos los campos de contraseña | Login, registro y nueva contraseña | Evitar errores al escribir |
| 3 | Se quita "Volver al historial" de la pantalla de resultado | Resultado del análisis | Flujo más claro: guardar o hacer un nuevo análisis |
| 4 | Filtro por fecha inicial y final en lugar de "últimos 7/30 días" | Historial | Consultar cualquier periodo |
| 5 | Se quita "Nuevo análisis" del historial | Historial y estado vacío | Ya existe en el menú; evita botones repetidos |
| 6 | Daño resaltado con etiqueta de color por nivel | Tarjetas del historial | Identificar rápido los casos graves |
| 7 | Estadísticas con filtros de fruto y fechas, daño promedio por fruto y muestras por nivel; se quita "Consultar historial" | Estadísticas | La sección mostraba solo conteos; ahora responde a los filtros |

**Impacto:** cambia la regla de contraseña para cuentas nuevas y restablecimientos; las cuentas existentes siguen entrando igual. No cambia la base de datos.
**Verificación:** compilación y lint del frontend sin errores; 84 pruebas del backend pasan; revisión manual del formulario de registro.
**Desplegado:** 2026-11-03, frontend y API en Vercel.
**Pendiente:** revisión de otro integrante y capturas de evidencia.
**Fuera de este cambio:** filtro por nivel en el historial (issue #7).

## CC-002 · Correcciones tras revisar la demo y comentarios de la docente

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | "Volver al historial" solo aparece si el detalle se abrió desde el historial; tras guardar, el botón dice "Ir al historial" | Detalle y pantalla de guardado | Al terminar un análisis no se venía del historial |
| 2 | Fechas legibles en hora local (antes se veía el formato técnico con microsegundos) | Historial y detalle | Las fechas se leían mal |
| 3 | El correo del menú lateral ya no se corta con el botón de salir, que ahora dice "Salir" | Menú lateral | Se perdían letras |
| 4 | "Ver detalle" y "Editar análisis" en el mismo renglón, más pequeños y con resaltado propio | Tarjetas del historial | Recomendación de la docente |
| 5 | El historial muestra 10 registros por página (antes 3) | Historial | Pedido del equipo |
| 6 | Se quitan los textos técnicos (OpenCV, YOLO, Supabase, "copia local", "Hora local") del pie, historial y avisos | Pie de página y textos de pantalla | No son relevantes para el usuario final |

**Verificación:** compilación y lint del frontend sin errores.
**Desplegado:** 2026-11-03, frontend y API en Vercel.
**Pendiente:** capturas.

## CC-003 · Nivel de daño legible y validación del fruto seleccionado

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | El nivel (Sano, Leve, Moderado, Severo) pasa a una etiqueta suave junto al porcentaje de daño, en vez de texto pequeño | Tarjetas del historial | El texto se perdía; ahora se lee sin competir con el porcentaje |
| 2 | La API rechaza (422) fotos que claramente son del otro fruto: foto de jitomate con aguacate elegido o foto de aguacate con jitomate elegido | Backend (`main.py`, `verificar_fruto_coincide`) | Evitar análisis en el fruto equivocado |
| 3 | Pantalla de error propia: "La fotografía no coincide", con el motivo y los botones "Cambiar de fruto" y "Repetir captura" (sin "Reintentar", que fallaría igual) | Frontend | Que el usuario entienda qué corregir |
| 4 | Pruebas nuevas: rechazo en ambos sentidos y aceptación cuando coincide; las pruebas de aguacate ahora usan fotos verdes | Backend (`tests/`) | Cobertura del nuevo comportamiento |

**Alcance y límite:** la regla se basa en el color (jitomate rojo vivo, aguacate verde o muy oscuro) y es conservadora: solo rechaza con evidencia clara. Un jitomate verde o muy inmaduro, o un aguacate rojizo, no se detecta de forma confiable; para eso se necesita un clasificador del modelo de IA. Está pendiente probarla con fotos reales del equipo.
**Verificación:** 87 pruebas del backend pasan (84 anteriores + 3 nuevas); compilación y lint del frontend sin errores.
**Desplegado:** 2026-11-03, frontend y API en Vercel.
**Pendiente:** prueba con más fotos reales (jitomate con aguacate elegido y fotos que sí coinciden).

## CC-004 · Fotos HEIF y selector de tejido

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | La app acepta fotos HEIF/HEIC; se convierten a JPG en el navegador antes de mostrarlas y enviarlas | Frontend (`App.tsx`, dependencia `heic-to`) | La mayoría de las fotos recolectadas están en HEIF |
| 2 | El tipo de tejido del aguacate (Cáscara / Pulpa) pasa de lista desplegable a dos botones con su descripción | Captura de muestra | Más claro y rápido de elegir |

| 3 | Las fotos de más de 12 megapíxeles se reducen a 1600 px antes de enviarlas; los píxeles de la calibración se ajustan con la misma proporción | Frontend (`prepararParaEnvio`) | Al probar en la demo, una foto HEIF de cámara (más de 20 MP al convertirla) fue rechazada por la API |
| 4 | El límite de peso por foto baja de 3.5 MB a 1 MB, y la reducción prueba varias calidades hasta cumplirlo | Frontend (`prepararParaEnvio`) | El aguacate de cáscara y el jitomate envían dos fotos; dos fotos de 3.5 MB superaban los 4.5 MB que permite Vercel y la demo mostraba "Conexión perdida" |

**Impacto:** la librería de conversión (unos 800 KB comprimidos) se descarga solo cuando se elige una foto HEIF. La API no cambia; recibe JPG.
**Verificación:** conversión probada en Chromium con un archivo HEIC real (900×1200 px); compilación y lint sin errores.
**Observación (sin cambio):** el análisis con OpenCV no detecta las manchas pequeñas del aguacate (0.00 %). Se probaron umbrales más sensibles con las capturas y no mejoran de forma confiable; la solución es el modelo YOLO entrenado con el etiquetado de daño en Roboflow.
**Desplegado:** primera parte (HEIF y selector) el 2026-11-03; la reducción de fotos grandes queda pendiente de despliegue.
**Pendiente:** prueba con fotos HEIF reales tras el despliegue.

## CC-005 · Detección del contorno en aguacates oscuros

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Si el contorno por saturación no es confiable (toca el borde de la foto o es muy irregular), se usa un segundo método basado en la diferencia con el color del fondo, que ignora objetos pegados al borde | Backend (`main.py`, `_contorno_por_fondo`) | En la demo, un aguacate Hass casi negro se medía solo en parte, o se tomaba el fondo oscuro como fruto |
| 2 | Prueba nueva con un fruto oscuro y desorden pegado al borde; falla con el código anterior y pasa con el nuevo | Backend (`tests/`) | Evitar que el problema regrese |

**Impacto:** las fotos que ya funcionaban (jitomate rojo, aguacate de pulpa) siguen usando el método anterior; el nuevo solo entra cuando el primero no es confiable. Probado con capturas reales: el contorno de las dos vistas del aguacate oscuro pasó de cubrir una parte o el fondo a ajustarse al fruto.
**Límite:** esto mejora el contorno del fruto, no la detección de manchas. En frutos de piel oscura el daño sigue sin detectarse de forma confiable con OpenCV; se resuelve con el modelo YOLO.
**Verificación:** 88 pruebas del backend pasan (87 + 1 nueva).
**Desplegado:** 2026-11-03, API en Vercel.
**Pendiente:** prueba con las fotos originales.

## CC-006 · Reemplazar una foto en particular y contorno más fiel en fondos con sombra

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Botón "Reemplazar esta foto" bajo cada fotografía, en captura y en revisión; sustituye solo esa vista y borra solo su calibración | Frontend (`FotoEditable`, `elegirArchivo`) | Antes solo se podía reemplazar la primera foto o todas |
| 2 | El segundo método de contorno sube el umbral hasta encontrar un objeto completo y compacto, y recorta salientes delgadas | Backend (`main.py`, `_contorno_por_fondo`) | En una foto de aguacate con fondo con viñeteo y sombra, el contorno cubría media fruta y un lóbulo de sombra |

**Verificación:** 88 pruebas del backend pasan; compilación y lint del frontend sin errores; contornos revisados a ojo en 5 imágenes reales (2 vistas de aguacate oscuro, una tercera con sombra, un jitomate y un aguacate de pulpa).
**Límite:** en fondos con viñeteo todavía puede quedar un pequeño halo pegado al fruto. El análisis puede corregirse con "Editar análisis".
**Desplegado:** 2026-11-03, frontend y API en Vercel.
**Pendiente:** prueba con las fotos originales.

## CC-007 · Importar la siguiente vista sin perder la primera

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Con una foto ya cargada, el botón de importar pasa a "Importar siguiente vista" y agrega la foto sin borrar la anterior; "Importar fotografías" solo aparece cuando no hay ninguna | Frontend, captura de muestra | Importar con una foto cargada reemplazaba todo el conjunto, lo que no coincidía con "Capturar siguiente vista" |

**Verificación:** compilación y lint del frontend sin errores.
**Desplegado:** 2026-11-03, frontend en Vercel.
**Pendiente:** prueba.

## CC-008 · Los errores de calidad indican qué vista falló

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Con dos fotos, los errores de calidad (borrosa, oscura, sin fruto) empiezan con "Vista 1:" o "Vista 2:" | Backend (`main.py`) | La pantalla mostraba la primera foto aunque la borrosa fuera la segunda, y el usuario no sabía cuál cambiar |
| 2 | Prueba nueva: con una foto nítida y una borrosa, el error indica "Vista 2" | Backend (`tests/`) | Cubrir el comportamiento |

**Verificación:** 89 pruebas del backend pasan.
**Desplegado:** 2026-11-03, API en Vercel.
**Pendiente:** prueba con las fotos que fallaban.

## CC-009 · Detección de fotos desenfocadas más confiable

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | La nitidez se mide siempre a 320 px de lado mayor y el umbral pasa de 30 a 25 | Backend (`main.py`, `_nitidez`, `UMBRAL_NITIDEZ`; analizadores OpenCV y YOLO) | Una foto real de jitomate brillante sobre mármol, enfocada, daba nitidez 8.6 a 800 px y se rechazaba como desenfocada |

**Evidencia:** con dos fotos reales del equipo, la nitidez a 320 px es 50.8 y 48.6 (pasan); las mismas fotos con desenfoque leve dan 19.3 y 11.3 (se rechazan). Antes, a 800 px, daban 8.6 y 39.2, así que la primera se rechazaba y la segunda pasaba por poco.
**Verificación:** 89 pruebas del backend pasan.
**Defecto conocido (sin cambio):** en la foto de jitomate con moho visible (dos lesiones grises con halo blanco) el análisis con OpenCV da 0.00 %. Las lesiones son más claras que la piel, y la regla actual busca zonas más oscuras. Se probó detectar la pérdida de saturación y no es confiable (0.2 %, y los reflejos brillantes podrían marcarse como daño). Se resuelve con el modelo YOLO entrenado con ejemplos como este.
**Desplegado:** 2026-11-03, API en Vercel.
**Pendiente:** prueba con más fotos reales.

## CC-010 · Opciones del editor de análisis más claras

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Mientras se confirma la edición ("¿Aplicar estos cambios?") se oculta "Recalcular y revisar cambios" | Editor de análisis | Había dos botones verdes principales a la vez y no era claro cuál seguía |
| 2 | "Seguir editando" pasa a "Volver al editor", "Guardar avance y seguir editando" a "Guardar y seguir editando" y "Cancelar" a "Salir sin guardar" | Editor de análisis | Los nombres se parecían y no decían si guardaban o no |

**Verificación:** compilación y lint del frontend sin errores.
**Desplegado:** 2026-11-03, frontend en Vercel.
**Pendiente:** prueba.

## CC-011 · Coherencia al capturar y reemplazar fotografías

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Con todas las fotos completas ya no aparecen "Capturar siguiente vista" ni "Importar siguiente vista"; salen "Analizar muestra" (o "Reintentar análisis" si hubo error) y "Cambiar fotografías" | Pantalla de captura | Tras un error de análisis (por ejemplo, imagen desenfocada) se volvía a ofrecer capturar una vista que no existe |
| 2 | En el editor, cada foto tiene "Reemplazar esta foto"; el botón general pasa a "Agregar fotografía faltante" y solo aparece si falta una vista | Editor de análisis | "Agregar o reemplazar fotografías" borraba las dos fotos y dejaba solo la nueva |

**Verificación:** compilación del frontend sin errores.
**Desplegado:** 2026-11-03, frontend en Vercel.
**Pendiente:** prueba.

## CC-012 · Barra superior sin etiqueta repetida

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Se quita la etiqueta "ANÁLISIS"; arriba queda solo el avatar con el menú de cuenta | Barra superior | La etiqueta no informaba nada. Se probó mostrar nombre y correo arriba, pero ya aparecen en la barra lateral junto a "Salir", así que se dejó solo ahí |

**Verificación:** compilación del frontend sin errores.
**Desplegado:** 2026-11-03, frontend en Vercel.
**Pendiente:** prueba.

## CC-013 · Botón de ayuda y correo de soporte

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Botón "Ayuda" en la barra superior con consejos para la fotografía y "Reportar un problema" | Barra superior | El usuario no tenía cómo avisar de un problema con la foto o con el sistema |
| 2 | "Reportar un problema" abre un correo a `escala.itt.soporte@gmail.com` con asunto, usuario, fecha, pantalla y mensaje de error ya escritos | Barra superior | El equipo recibe los datos necesarios sin pedirlos al usuario |

**Nota:** solo se usa la dirección (pública). La contraseña de la cuenta no se guarda en el repositorio. Para que la app envíe correos de recuperación desde esa cuenta hay que configurar las variables `SMTP_*` en Vercel con una contraseña de aplicación (pendiente, lo hace el equipo).
**Verificación:** compilación del frontend sin errores.
**Desplegado:** 2026-11-03, frontend en Vercel.
**Pendiente:** prueba.

## CC-014 · Verificación de correo al crear la cuenta

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Al registrarse la cuenta queda pendiente y se envía un enlace de confirmación (vence en 24 h); sin abrirlo no se puede iniciar sesión | Backend (`auth.py`, `seguridad.py`, `models.py`, `schemas.py`) | Comprobar que el correo existe y es de quien se registra |
| 2 | Nuevos endpoints `POST /api/auth/verificar` y `POST /api/auth/reenviar-verificacion` (esta responde igual exista o no la cuenta) | Backend | Confirmar el enlace y pedir otro |
| 3 | El inicio de sesión responde 403 "Verifica tu correo…" solo después de acertar la contraseña | Backend | No revelar qué correos están registrados |
| 4 | Restablecer la contraseña con el enlace del correo también marca el correo como verificado | Backend | Abrir ese enlace prueba que el correo es suyo |
| 5 | Pantalla "Confirma tu correo" tras registrarse, mensaje al abrir el enlace y botón "Reenviar enlace de verificación" en el inicio de sesión | Frontend | Guiar a la persona en el proceso |
| 6 | Columna nueva `usuarios.correo_verificado_en` y script `backend/migracion_verificacion_correo.sql` que marca como verificadas las cuentas existentes | Base de datos (Supabase) | Que las cuentas anteriores sigan entrando |
| 7 | Si el servidor de correo (SMTP) no está configurado, la cuenta se verifica sola | Backend | Evitar dejar a todos fuera en desarrollo o si falla la configuración |

**Verificación:** 98 pruebas del backend pasan (9 nuevas); compilación y lint del frontend sin errores.
**Orden de despliegue:** 1) ejecutar el SQL en Supabase, 2) desplegar la API, 3) desplegar el frontend. Si la API se despliega antes que el SQL, el inicio de sesión falla.
**Límite conocido:** el reenvío del enlace no tiene límite de frecuencia; Gmail limita por su cuenta el envío diario.
**SQL ejecutado en Supabase:** 2026-11-03.
**Desplegado:** 2026-11-03, API y frontend en Vercel.
**Pendiente:** probar con un correo real.

## CC-015 · Mezcla de los cambios de Carlos (PR #18, rama `arreglo-editar`)

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Se mezcla `main` (commits de Carlos del 3 nov: porcentaje por vista promediado al 50 %, editor que pinta el daño por debajo del contorno, textos actualizados) | Backend, frontend y docs | Tener los cambios del equipo antes de la presentación |
| 2 | Se restaura `psycopg[binary]` en `backend/requirements.txt` | Backend | El PR #18 lo cambió a `psycopg` a secas, y en Vercel falta la librería del sistema que necesita; la API podría no arrancar |

**Verificación:** la mezcla no tuvo conflictos; 100 pruebas del backend pasan (incluye las nuevas de Carlos); compilación y lint del frontend sin errores.
**Desplegado:** 2026-11-03, API y frontend en Vercel.
**Pendiente:** probar el cálculo con dos vistas.

## CC-016 · Escala como aplicación instalable (PWA)

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Manifiesto de la aplicación (nombre, colores, modo `standalone`) e íconos de 192 y 512 px, uno "maskable" y el de iPhone, hechos con el logo de Escala | Frontend (`vite.config.ts`, `public/icons/`, `index.html`) | Que el navegador permita instalar Escala como una aplicación |
| 2 | Service worker con `vite-plugin-pwa` y actualización automática | Frontend | Requisito de instalación; con la actualización automática no se quedan versiones viejas después de un despliegue |
| 3 | El service worker solo guarda la parte visual (16 archivos, unos 456 KB). Las peticiones a `/api/` y la librería HEIF no se guardan | Frontend | Que los análisis y los datos siempre vengan del servidor y la instalación sea ligera |
| 4 | Botón "Instalar app" en la barra superior (solo aparece si el navegador lo permite y la app no está instalada) y una nota en Ayuda con los pasos para iPhone y otros navegadores | Frontend (`App.tsx`) | Hacer visible la instalación sin depender del menú del navegador |
| 5 | Dependencias nuevas de desarrollo: `vite-plugin-pwa` y `workbox-window` | `package.json` | Generar el service worker |

**Verificación:** compilación y lint sin errores; con la versión compilada servida en local, Chrome no reporta errores de instalación, el service worker queda activo, el manifiesto tiene nombre, modo `standalone` y 3 íconos, y en el caché no hay peticiones a la API.
**Límites:** la instalación no permite analizar sin internet, porque el análisis se hace en la API. El botón "Instalar app" no se pudo probar en el navegador de pruebas; hay que comprobarlo en Chrome o en un celular Android. `npm audit` marca 6 avisos de gravedad baja y moderada en `workbox-build`, una herramienta que solo se usa al compilar y no se envía a los usuarios.
**Despliegue:** además de `src`, hay que copiar `public`, `index.html`, `vite.config.ts`, `package.json` y `package-lock.json` a la carpeta que se despliega.
**Pendiente:** despliegue y prueba de instalación en un dispositivo.

## CC-017 · Miniaturas en el historial desde otros dispositivos

**Rama:** `feature/ajustes-ui` (mismo PR #17)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | La lista del historial (`GET /api/analisis`) devuelve para cada análisis el enlace temporal (1 hora) de su primera foto | Backend (`analisis.py`) | En un dispositivo distinto al que hizo el análisis, la tarjeta mostraba la ilustración por defecto porque la lista no traía fotos y no había copia local |
| 2 | Los enlaces de toda la página se piden a Supabase Storage en **una sola petición** (`crear_urls_firmadas`) | Backend (`storage.py`) | Pedirlos uno por uno costaría una petición por análisis |
| 3 | Si Storage falla, la lista sigue saliendo, sin miniaturas | Backend | Que un fallo de imágenes no deje sin historial |
| 4 | Si el enlace de una foto vence o no carga, la tarjeta muestra la ilustración en lugar de una imagen rota | Frontend (`Fruta`) | Evitar el ícono de imagen rota |

**Prueba de costo (antes de implementar):** con latencia simulada de 0.10 s por petición a Storage, 100 análisis tardaban 10.1 s uno por uno y 0.10 s en lote; con 0.25 s, 25.1 s contra 0.25 s. Uno por uno habría superado el límite de 10 s de las funciones de Vercel.
**Verificación:** 106 pruebas del backend pasan (6 nuevas); compilación y lint del frontend sin errores.
**Límite conocido:** la petición por lote a Supabase está probada con una simulación, no con Storage real; hay que comprobarla en producción.
**Pendiente:** despliegue y prueba en el celular.

## CC-018 · Excel con resumen y gráficas de daño por tratamiento y por grado

**Rama:** `feature/excel-sin-areas` · **Commit:** `5d0fc88` (subido directo a `main`, sin PR)

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Se quitan las columnas "Área total (cm²)" y "Área dañada (cm²)" del Excel | Exportación | Ya no se usan |
| 2 | El Excel lo genera el backend como `.xlsx` con la librería XlsxWriter, en el nuevo endpoint `POST /api/analisis/exportar` (pide sesión); el frontend envía las filas filtradas del historial y descarga el archivo | Backend (`exportacion.py`, `main.py`, `requirements.txt`) y frontend (`App.tsx`, `api/cliente.ts`) | El formato anterior (`.xls` de Excel 2003 armado en el navegador) no admite gráficas |
| 3 | Hoja "Análisis": tabla con encabezado verde, filtros, fila de títulos fija, barra de color en el daño y contorno negro; los números y fechas se guardan como números y fechas | Exportación | Poder promediar y filtrar en Excel; antes todo era texto |
| 4 | Hoja "Resumen": daño por tratamiento y por fruto y grado con n, promedio, desviación estándar muestral (n − 1), mínimo y máximo, y una gráfica de columnas con barras de ± 1 desviación estándar para cada tabla | Exportación | Pedido de agregar gráficas del daño por tratamiento y por grado con su desviación estándar |
| 5 | Los grados se agrupan por fruto ("Jitomate · grado 2") y los análisis sin tratamiento van en "Sin tratamiento" | Exportación | Cada fruto tiene su propia escala de grados |

**Verificación:** 118 pruebas del backend pasan (7 nuevas en `tests/test_exportacion.py`); compilación del frontend sin errores; el archivo se abrió en Excel 16 sin pedir reparación y se revisaron las gráficas exportadas como imagen. El usuario probó la exportación desde el historial con su cuenta.
**Error corregido durante el desarrollo:** las barras de error mostraban números de fila y columna en lugar de la desviación estándar, porque XlsxWriter tomaba el rango como valores literales; se usa la referencia de Excel (`=Resumen!$D$…`) y una prueba lo vigila.
**Límites:** el contorno de las tablas es de línea delgada (se aplica con formato condicional para no perder el formato de número). La desviación estándar queda vacía en grupos con un solo análisis. Los análisis anteriores a los tratamientos (PR #19) salen como "Sin tratamiento" y sin temperatura ni días.
**Despliegue:** la API necesita instalar `XlsxWriter`, ya incluida en `backend/requirements.txt`. Cada integrante debe ejecutar `pip install -r requirements.txt` al bajar el cambio.
**Pendiente:** revisión de otro integrante (no pasó por PR), despliegue y prueba de la exportación en el sitio publicado.

## CC-019 · Etiqueta del fruto, comentarios, resultados obtenidos y edición de tratamientos

**Rama:** `feature/etiqueta-resultados-tratamientos`

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Campo "Etiqueta del fruto" (obligatorio en la pantalla, máx. 60) al inicio de Datos de almacenamiento | Nuevo análisis y editor (`CamposAlmacenamiento`), backend (`analisis.py`) | Identificar la muestra con un nombre del investigador |
| 2 | Caja "Comentarios" (opcional, máx. 1000) debajo del selector de tratamiento | Nuevo análisis y editor | Registrar cantidades, porciones y tiempos del tratamiento |
| 3 | "Temperatura de la foto" pasa a "Temperatura del fruto" | Formulario y detalle | Corrección del texto |
| 4 | Ir a Tratamientos ya no borra el análisis en curso: aviso "Tu análisis en curso se conserva" con botón "Volver al análisis"; el tratamiento recién creado queda seleccionado; el menú dice "Continuar análisis" y regresa a la misma pantalla; el borrado solo ocurre con "Descartar y empezar de nuevo" o tras guardar | `App.tsx` (`abrirAnalisis`, `vaciarFormularioAnalisis`, `ultimaVistaAnalisis`) | Antes la única forma de volver era "Nuevo análisis", que vaciaba fotos y datos |
| 5 | El ID interno deja de mostrarse; en su lugar va la etiqueta (tarjetas, inicio, detalle, guardado, eliminación, Excel). El buscador del historial y de estadísticas pasa a "Etiqueta del fruto" | Frontend y Excel (`exportacion.py`) | El ID es un dato interno de la base de datos |
| 6 | Botón "Exportar a Excel" fuera de los filtros, arriba a la derecha | Historial | Pedido de diseño |
| 7 | Tarjeta "Uso de tratamientos" con las veces que se usó cada tratamiento según los filtros | Estadísticas | Nueva métrica pedida |
| 8 | Botones "Editar" y "Eliminar" en la tabla de tratamientos, con columna "Usos". Solo se elimina un tratamiento sin usar (`409` si está en uso); editar cambia el nombre en todos los análisis que lo usan | Tratamientos y `tratamientos.py` (`PATCH` y `DELETE`) | Corregir errores de captura sin romper el historial, porque el catálogo es compartido |
| 9 | Apartado "Resultados obtenidos" en el detalle de cada muestra (texto hasta 5000 caracteres, con fecha de actualización), accesible desde el historial y desde "Análisis guardado"; endpoint `PATCH /api/analisis/{id}/resultados` | Detalle (`ResultadosObtenidos`) y `analisis.py` | Registrar lo observado después del tratamiento |
| 10 | El Excel agrega "Comentarios del tratamiento" y "Resultados obtenidos" | Exportación | Que el archivo tenga todo lo registrado |
| 11 | Los campos numéricos de Datos de almacenamiento tienen el mismo estilo que el resto | `App.css` | Se veían pequeños y sin borde |

**Base de datos:** 4 columnas nuevas opcionales en `analisis` (`etiqueta`, `comentario_tratamiento`, `resultados`, `resultados_actualizado_en`) y un índice; script `backend/migracion_etiqueta_resultados.sql`. Son cambios aditivos: los análisis anteriores quedan "Sin etiqueta".
**Compatibilidad:** si un cliente no envía la etiqueta o los comentarios al editar, se conservan los guardados.
**Verificación:** 130 pruebas del backend pasan (12 nuevas en `tests/test_etiqueta_resultados.py`); compilación y lint del frontend sin errores; recorrido en navegador con API local (base temporal, Storage simulado) con 30 comprobaciones sin fallas, incluida la conservación de fotos y datos al ir a Tratamientos y volver; revisión visual en escritorio y a 400 px.
**Orden de despliegue:** 1) ejecutar el SQL en Supabase, 2) desplegar la API, 3) desplegar el frontend. Si la API se despliega antes que el SQL, fallan las consultas de análisis.
**Pendiente:** revisión de otro integrante, despliegue y prueba con fotos reales. (El SQL se ejecutó en Supabase el 2026-11-13: 4 columnas e índice creados, 22 análisis intactos.)

## CC-020 · Mi perfil, menú de cuenta, Soporte, paginación con flechas y logo del Tec

**Rama:** `feature/etiqueta-resultados-tratamientos`

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Paginación del historial con dos botones de flecha (anterior / siguiente) y "Página X de Y"; la flecha se deshabilita en la primera o última página y la vista sube al inicio de la lista al cambiar | Historial (`Paginador`) | Sustituir los botones grandes "Siguiente página" / "Página anterior" |
| 2 | En celular, el pie de cada página deja espacio para la barra de navegación fija | `App.css` | La barra tapaba el final de todas las pantallas |
| 3 | "Ayuda" pasa a "Soporte" | Barra superior | Pedido de diseño |
| 4 | El menú del avatar solo tiene "Ver perfil" y "Cerrar sesión" (con nombre y correo arriba); se cierra al tocar fuera o con Escape. Se quitó el botón "Menú ☰" del celular porque la barra inferior ya tiene la navegación | Barra superior | Pedido de diseño |
| 5 | Pantalla "Mi perfil": foto de perfil (subir, cambiar, quitar), nombre, correo (con confirmación y contraseña actual), contraseña (actual, nueva con requisitos y confirmación) y eliminar cuenta (contraseña + escribir ELIMINAR). También se abre desde el nombre en la barra lateral | `perfil/Perfil.tsx`, endpoints `/api/perfil` (`perfil.py`) | Pedido de diseño |
| 6 | La foto de perfil se muestra en el avatar de la barra superior, el menú y la barra lateral | `componentes/Comunes.tsx` (`Avatar`) | Consistencia |
| 7 | Logo TecNM / Instituto Tecnológico de Tepic en las pantallas de acceso y en un pie discreto de la app (su posición final se ajustó en CC-021) | `assets/logos-tec.png`, `institutional-footer` | Identidad institucional sin competir con la marca de Escala |

**Validaciones del perfil (en pantalla y en el servidor):**
- Nombre: obligatorio, máx. 100.
- Correo: formato válido, distinto del actual, no usado por otra cuenta (`409`), escrito dos veces y con la contraseña actual. Con SMTP activo, el correo nuevo queda pendiente de verificar (se manda el enlace y un aviso al correo anterior); la sesión actual sigue abierta.
- Contraseña: la actual es obligatoria; la nueva cumple las mismas reglas del registro y debe ser distinta. Al cambiarla se cierran las demás sesiones y esta recibe un token nuevo; se avisa por correo.
- Eliminar cuenta: contraseña + escribir ELIMINAR. Borra la cuenta, sus análisis, sus fotos en Storage y la foto de perfil; los tratamientos se conservan porque son compartidos.
- Foto: JPG, PNG o WEBP, máx. 5 MB, mínimo 64 × 64 px; se recorta al centro y se guarda como JPEG de 320 × 320 en `perfiles/{id}/foto.jpg` del bucket privado. Se sirve con enlace firmado.
- Una contraseña actual incorrecta responde `400` (no `401`, para no cerrar la sesión) y cuenta para el mismo bloqueo de 5 intentos / 15 minutos del inicio de sesión.

**Base de datos:** sin cambios de esquema (la foto vive solo en Storage).
**Otros:** `storage.subir_objeto` acepta `reemplazar=True` (`x-upsert`); `seguridad.py` interpreta como UTC las fechas sin zona horaria al comparar el cambio de contraseña (SQLite en pruebas).
**Verificación:** 140 pruebas del backend pasan (10 nuevas en `tests/test_perfil.py`); compilación, lint y build del frontend sin errores nuevos; recorrido en navegador con 24 comprobaciones sin fallas (menú, Soporte, logo, nombre, foto, correo, contraseña, eliminación de cuenta, celular a 400 px).
**Pendiente:** revisión de otro integrante, despliegue y probar la subida de foto contra el Storage real de Supabase.

## CC-021 · Logos del Tec en el acceso y créditos del equipo

**Rama:** `feature/etiqueta-resultados-tratamientos`

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | En inicio de sesión, registro, recuperar contraseña y verificación de correo, los logos TecNM / Instituto Tecnológico de Tepic van arriba a la izquierda (240 px en escritorio, 190 px en celular) | `App.tsx` (`institutional-header`), `App.css` | Identidad institucional visible sin tapar el formulario |
| 2 | Debajo del formulario de acceso, en lugar del logo: "**Escala** by Germán Díaz · Omar Jiménez · Rodrigo Parida" | `App.tsx` (lista `AUTORES`), `App.css` (`.credits`) | Créditos del equipo |
| 3 | El pie de las pantallas internas queda en tres partes: créditos a la izquierda, logos del Tec al centro y "Proyecto Escala · Instituto Tecnológico de Tepic" a la derecha; en celular se apilan centradas sobre la barra de navegación | `institutional-footer` | Pedido de diseño |

**Base de datos y API:** sin cambios.
**Verificación:** compilación, lint y build del frontend sin errores; revisión visual del acceso y del pie en escritorio y a 400 px, sin desbordamiento horizontal.
**Pendiente:** revisión de otro integrante y despliegue junto con CC-019 y CC-020.

## CC-022 · Inicio de sesión con Google y equipo de desarrollo en Soporte

**Rama:** `feature/login-google`

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | Botón "Continuar con Google" en inicio de sesión y registro (Google Identity Services); solo aparece si el servidor tiene `GOOGLE_CLIENT_ID` | `componentes/BotonGoogle.tsx`, `App.tsx`, `AuthProvider.tsx` | Integrar una API externa de autenticación |
| 2 | `POST /api/auth/google` verifica el ID token (firma RS256 con las llaves públicas de Google, audiencia, emisor y vencimiento), exige correo verificado por Google y entrega la sesión normal; crea la cuenta o la une a la del mismo correo | `google_login.py`, `auth.py` | Acceso con cuenta de Google |
| 3 | `GET /api/auth/google/config` entrega el Client ID público para el frontend | `auth.py` | No hay que recompilar el frontend para activarlo |
| 4 | Soporte muestra "Equipo de desarrollo" (Germán Díaz, Omar Jiménez, Rodrigo Parida) y el correo de contacto | `App.tsx`, `App.css` | Dar a conocer a los desarrolladores |
| 5 | Página pública de aviso de privacidad (`/privacidad.html`) con enlace en el pie; excluida del service worker para que abra directo | `public/privacidad.html`, `vite.config.ts`, `App.tsx` | Requisito de Google para publicar la pantalla de consentimiento |
| 6 | Logos del Tec dentro de la sección "Equipo de desarrollo" de Soporte; el pie dice "Desarrollado por…" con el enlace de privacidad | `App.tsx`, `App.css` | Reunir institución, equipo y contacto en un solo lugar |
| 7 | Mi perfil avisa a las cuentas creadas con Google que deben crear una contraseña con "¿Olvidaste tu contraseña?" antes de cambiar el correo, la contraseña o eliminar la cuenta | `perfil/Perfil.tsx` | Evitar que parezca un error |

**Base de datos:** sin cambios (la cuenta de Google usa una contraseña aleatoria que nadie conoce).
**Límites:** una cuenta creada con Google no tiene contraseña conocida; para cambiarla o eliminar la cuenta desde Mi perfil primero debe usar "¿Olvidaste tu contraseña?".
**Configuración:** variable `GOOGLE_CLIENT_ID` en la API; en Google Cloud, origen autorizado de JavaScript = URL del frontend.
**Verificación:** 171 pruebas del backend (12 nuevas con tokens RS256 firmados de prueba: audiencia, emisor, vencimiento, firma ajena, sin correo, correo sin verificar, cuenta desactivada, unión con cuenta existente); build del frontend sin errores.
**Pendiente:** crear el Client ID en Google Cloud, probar con una cuenta real y revisión de otro integrante.

## CC-023 · Aprobación de cuentas por un administrador
**Qué cambia:** con `ESCALA_REQUIERE_APROBACION=true`, quien se registra (correo o Google) queda como solicitud "pendiente" y no entra hasta que un administrador la apruebe en la pantalla "Solicitudes". Se avisa por correo a los administradores (si hay SMTP) y a la persona al decidir.
**Base de datos:** columna `usuarios.estado` (pendiente/aprobada/rechazada, por defecto `aprobada`): ejecutar `backend/migracion_aprobacion_cuentas.sql` antes de desplegar. Las cuentas existentes quedan aprobadas.
**API:** `GET /api/admin/solicitudes`, `POST /api/admin/usuarios/{id}/aprobar|rechazar` (solo administrador).
**Configuración:** `ESCALA_REQUIERE_APROBACION`, opcional `ADMIN_CORREOS`, `FRONTEND_URL`. Con la bandera apagada todo se comporta como antes.
**Verificación:** 180 pruebas del backend (6 nuevas); build del frontend sin errores.
**Pendiente:** asignar el rol administrador (SQL) y revisión de otro integrante.

## CC-024 · Archivo del laboratorio, revocar acceso y fondo de la pantalla de acceso
**Qué cambia:** al eliminar la cuenta la persona puede elegir "Dejar mis análisis al laboratorio": los análisis pasan a la cuenta interna "Archivo del laboratorio" (sin nombre ni correo, no puede iniciar sesión) y los administradores los ven y exportan a Excel en la pantalla "Archivo". En Solicitudes, los administradores pueden revocar el acceso a una cuenta aprobada y aprobar una rechazada. Las pantallas de acceso admiten una foto del plantel desenfocada (`frontend/public/fondo-instituto.webp`).
**Base de datos:** sin cambios (la cuenta del archivo se crea sola la primera vez).
**API:** `conservar_analisis` en `POST /api/perfil/eliminar`; `GET /api/admin/archivo` y `/api/admin/archivo/excel`.
**Verificación:** 183 pruebas del backend (3 nuevas); build del frontend sin errores.
**Pendiente:** aviso de privacidad actualizado; foto del plantel; decidir con la docente quién ve el archivo y si se mezcla con historiales (por ahora no).
