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

## 4. Activar YOLO en la API

En una terminal separada, activa el entorno `.venv-yolo` con las dependencias
del backend y Ultralytics/PyTorch. Desde la raíz del repositorio:

```powershell
Set-Location backend
$env:ESCALA_ANALYZER = "yolo-seg"
$env:ESCALA_YOLO_MODEL = "$PWD\models\best.pt"
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

La ruta `ESCALA_YOLO_MODEL` puede omitirse si los pesos están en
`backend\models\best.pt`. El endpoint `/api/salud` informa el analizador activo
y si existe el archivo de pesos. Si YOLO está seleccionado y falta el modelo o
la librería, la API devuelve un error explícito; no cambia silenciosamente al
algoritmo OpenCV.

Para volver al analizador previo:

```powershell
$env:ESCALA_ANALYZER = "opencv"
```

Reinicia la API después de cambiar estas variables.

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
