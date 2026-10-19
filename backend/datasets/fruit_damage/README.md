# Dataset YOLO-seg de daño en frutos

## Clases y anotaciones

El archivo `data.yaml` define estas clases, cuyos IDs deben mantenerse:

- `0: fruto`: contorno exterior del fruto completo.
- `1: dano`: un polígono por cada zona visible dañada.

Usa un anotador compatible con exportación **Ultralytics YOLO Segmentation**.
Por cada imagen debe existir un `.txt` con el mismo nombre base en el directorio
`labels` correspondiente. Cada fila representa una instancia:

```text
class_id x1 y1 x2 y2 x3 y3 ...
```

Las coordenadas `x` e `y` se normalizan entre `0` y `1` respecto al ancho y
alto de la imagen. Cada polígono requiere al menos tres puntos. Una fruta sana
se etiqueta con su polígono de clase `0` y no lleva instancias de clase `1`.
Las lesiones deben quedar dentro del contorno del fruto. Evita etiquetar fondo,
sombras proyectadas o reflejos como daño.

Incluye jitomates y aguacates sanos y dañados, distintas variedades, formas,
estados de madurez, cámaras, distancias y condiciones de luz. Separa las fotos
por fruto físico antes de dividir train/val/test, para que fotos del mismo fruto
no aparezcan en varios grupos. No se debe evaluar con imágenes usadas para
entrenar.

## Estructura

```text
fruit_damage/
  data.yaml
  images/
    train/
    val/
    test/
  labels/
    train/
    val/
    test/
```

No hay fotos ni etiquetas incluidas todavía; los directorios están preparados
para recibir datos autorizados por el usuario.
