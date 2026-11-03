# Pruebas de la API de análisis y validación de imágenes (Sprint 3, QA)

Pruebas automáticas con `pytest` y el cliente de pruebas de FastAPI. No necesitan
base de datos, internet ni claves: usan imágenes sintéticas generadas en memoria.

## Cómo correrlas

```
cd backend
pip install -r requirements-dev.txt
python -m pytest -q
```

Deben terminar sin fallos. También corren solas en GitHub Actions (`.github/workflows/ci.yml`)
en cada pull request y en cada push a `main`.

## Qué cubren

| Archivo | Qué comprueba | Requisitos |
|---|---|---|
| `tests/test_clasificacion.py` | Escala de jitomate (6 grados) y de aguacate (5 grados), límites exactos, nivel textual, valores fuera de rango. | RF-12 |
| `tests/test_analizar_validacion.py` | Fruto y tejido inválidos, cantidad de fotos por fruto/tejido, formato no permitido, firma falsa, archivo corrupto, más de 10 MB, imagen oscura, desenfocada o sin fruto, calibración incompleta, negativa o duplicada. | RF-06, RF-14, RNF-05 |
| `tests/test_analizar_resultado.py` | Respuesta completa, porcentaje como promedio del daño dentro del contorno de cada vista, peso igual aunque las máscaras tengan distinto tamaño, máscaras PNG consistentes, daño dentro del fruto, fruto sano en 0 %, repetibilidad, duplicados, calibración en cm, formatos PNG/WEBP, tiempo máximo de 10 s. | RF-10, RF-11, RF-12, RNF-02 |

## Límites conocidos

- Las imágenes son sintéticas: sirven para probar la lógica de la API, no la precisión del análisis.
  La precisión se mide aparte contra el etiquetado manual (Sprint 4).
- El analizador OpenCV actual detecta mal las lesiones grandes y uniformes y es sensible a la compresión
  JPEG (la compresión suaviza los bordes que usa para detectar daño). Por eso la prueba de "más manchas,
  mayor porcentaje" usa PNG.
- No se prueban todavía los endpoints autenticados de `/api/analisis` (guardado, historial) porque
  requieren base de datos y almacenamiento privado.
