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

La interfaz incluye inicio, captura/importación, análisis, historial, detalle,
estadísticas y estados de error. El historial parte de datos de demostración;
los análisis guardados durante el uso permanecen solo en memoria y se pierden
al recargar. No se configura ni se necesita una base de datos.

## YOLO-seg opcional

La API usa OpenCV por defecto. La integración YOLO-seg requiere un modelo
entrenado con máscaras anotadas del fruto y sus daños; no se incluyen dataset ni
pesos de modelo. Consulta [backend/YOLO_SEGMENTATION.md](backend/YOLO_SEGMENTATION.md)
para preparar imágenes y etiquetas, entrenar el modelo y activarlo en la API.
