# YOLO-seg para segmentar daño superficial

Esta integración espera un modelo **entrenado para ESCALA**, no usa los pesos
genéricos COCO como si detectaran lesiones. Las clases personalizadas están
definidas en `datasets/fruit_damage/data.yaml`: `fruto` (0) y `dano` (1).

El porcentaje devuelto es la unión de máscaras de daño recortada por la máscara
del fruto más grande, dividida entre los píxeles de esa máscara de fruto.
YOLO-seg es segmentación de instancias: se anotan polígonos separados para cada
lesión visible y un polígono para el contorno del fruto.

## 1. Preparar datos

Sigue `datasets/fruit_damage/README.md` y agrega imágenes y etiquetas YOLO-seg a
los splits `train` y `val`. El validador del script comprueba que existan
imágenes, etiquetas, polígonos normalizados y ambas clases en cada split.

No incluyas fotografías repetidas del mismo fruto en entrenamiento y validación.
Reserva también un conjunto `test` separado para medir resultados al final.

## 2. Instalar dependencias opcionales

La ejecución de OpenCV no necesita PyTorch ni Ultralytics. Para entrenar, crea
un entorno independiente con una versión de Python compatible con PyTorch
siguiendo su selector oficial, luego instala:

```powershell
py -3.12 -m venv .venv-yolo
.\.venv-yolo\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend\requirements.txt
python -m pip install -r backend\requirements-yolo.txt
```

Si `py -3.12` no está disponible, instala primero esa versión de Python o elige
una que PyTorch soporte en su página oficial de instalación. La versión actual
del entorno principal del proyecto puede no ser compatible con PyTorch.

## 3. Entrenar

Desde la raíz del repositorio, usando el entorno `.venv-yolo` activado:

```powershell
python backend\train_yolo_seg.py --epochs 100 --imgsz 640 --batch 8 --device cpu
```

Para usar una GPU CUDA compatible con PyTorch, usa `--device 0`. Los pesos
iniciales `yolo11n-seg.pt` se descargan al ejecutar el entrenamiento. Se pueden
cambiar con `--model`, y el dataset con `--data`.

Los mejores pesos quedan en:

```text
backend\runs\segment\fruit-damage\weights\best.pt
```

Cópialos a `backend\models\best.pt`. Ese archivo de pesos no se incluye en Git.

## 4. Exportar el modelo a ONNX (para Vercel)

PyTorch y Ultralytics pesan cientos de MB y no caben en una función de Vercel. Por eso
la API puede correr el modelo en formato **ONNX** con `onnxruntime`, que es ligero y ya
está en `requirements.txt`. Se exporta una sola vez, con el entorno `.venv-yolo`:

```powershell
yolo export model=backend\runs\segment\fruit-damage\weights\best.pt format=onnx imgsz=640
```

Copia el archivo resultante a `backend\models\` con el nombre del fruto:
`aguacate.onnx` o `jitomate.onnx`. Cada fruto usa su propio modelo; si falta, usa
`best.onnx` (un modelo general) y, si tampoco existe, la API sigue con OpenCV (modo `auto`).
Entre `.onnx` y `.pt` se prefiere el `.onnx`. A diferencia de los `.pt`, el `.onnx` **sí se sube a Vercel**
(`.vercelignore` solo deja fuera `models/*.pt`); pesa unos 10 MB con el modelo `n`.

## 5. Activar YOLO en la API

`ESCALA_ANALYZER` acepta tres valores:

| Valor | Qué hace |
|---|---|
| `opencv` | Solo el algoritmo de color (el valor por defecto). |
| `yolo-seg` | Solo YOLO-seg. Si falta el modelo o no detecta el fruto, la API devuelve un error claro. |
| `auto` | Usa YOLO-seg si hay modelo. Si no hay modelo, no abre o no detecta el fruto, cae a OpenCV. **Es el valor recomendado**, porque siempre entrega una primera máscara que la persona puede corregir con el pincel. |

En `auto`, los errores de calidad de la foto (muy oscura o desenfocada) se muestran igual
que siempre, y el campo `metodo` del resultado dice qué analizador produjo la máscara.

Para probarlo en local, desde la raíz del repositorio:

```powershell
Set-Location backend
$env:ESCALA_ANALYZER = "auto"
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

En Vercel se agrega la variable con `npx vercel env add ESCALA_ANALYZER production` y el
valor `auto`. `ESCALA_YOLO_MODEL` (ruta de un solo modelo para todos los frutos) y `ESCALA_YOLO_CONF` (confianza mínima, 0.25 por
defecto) son opcionales. `/api/salud` informa el analizador activo y, en `modelos_yolo`, si hay modelo de cada fruto.
Reinicia la API (o vuelve a desplegar) después de cambiar estas variables.

Si el modelo es un `.pt`, la API necesita Ultralytics instalado (entorno `.venv-yolo`); no
funciona en Vercel.

## Validación y limitaciones

Antes de interpretar el porcentaje como medida científica, compara las
máscaras sobre un conjunto de prueba con anotaciones revisadas por una persona.
Reporta métricas de segmentación (por ejemplo IoU/Dice por clase), error del
porcentaje de área, falsos positivos y falsos negativos por fruto y condición
de iluminación. Los umbrales de severidad actuales son de demostración, no
umbrales agronómicos validados.

Ultralytics ofrece términos AGPL-3.0 y Enterprise; revisa la licencia del
proyecto antes de distribuir o integrar el modelo en un producto.

Referencias oficiales:

- [Ultralytics instance segmentation](https://docs.ultralytics.com/tasks/segment/)
- [Ultralytics training](https://docs.ultralytics.com/modes/train/)
- [PyTorch: instalación](https://pytorch.org/get-started/locally/)
- [Licencias de Ultralytics](https://www.ultralytics.com/license)
