"""Train a YOLO instance-segmentation model for fruit and damage masks."""

from __future__ import annotations

import argparse
from importlib import import_module
from pathlib import Path
from typing import Any

import yaml

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
EXPECTED_NAMES = {0: "fruto", 1: "dano"}


def validar_dataset(ruta_yaml: Path) -> dict[str, Any]:
    if not ruta_yaml.is_file():
        raise FileNotFoundError(f"No existe el archivo de datos: {ruta_yaml}")

    with ruta_yaml.open(encoding="utf-8") as archivo:
        configuracion = yaml.safe_load(archivo)
    if not isinstance(configuracion, dict):
        raise ValueError("La configuración YAML debe ser un objeto.")

    names = configuracion.get("names")
    if names != EXPECTED_NAMES:
        raise ValueError(
            "data.yaml debe conservar las clases 0: fruto y 1: dano."
        )

    raiz_configuracion = Path(configuracion.get("path", ruta_yaml.parent))
    if not raiz_configuracion.is_absolute():
        raiz_configuracion = (ruta_yaml.parent / raiz_configuracion).resolve()

    clases_por_split: dict[str, set[int]] = {}
    for split in ("train", "val"):
        ruta_imagenes = raiz_configuracion / configuracion[split]
        ruta_etiquetas = raiz_configuracion / "labels" / split
        imagenes = [
            path
            for path in ruta_imagenes.iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
        ] if ruta_imagenes.is_dir() else []
        if not imagenes:
            raise ValueError(f"No hay imágenes de entrenamiento en {ruta_imagenes}")

        clases: set[int] = set()
        for imagen in imagenes:
            etiqueta = ruta_etiquetas / f"{imagen.stem}.txt"
            if not etiqueta.is_file():
                raise ValueError(f"Falta la etiqueta YOLO de segmentación: {etiqueta}")
            for numero_linea, linea in enumerate(
                etiqueta.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if not linea.strip():
                    continue
                valores = linea.split()
                if len(valores) < 7 or len(valores[1:]) % 2:
                    raise ValueError(
                        f"Polígono inválido en {etiqueta}:{numero_linea}; "
                        "cada objeto requiere al menos 3 pares x,y."
                    )
                clase = int(valores[0])
                if clase not in EXPECTED_NAMES:
                    raise ValueError(
                        f"Clase {clase} desconocida en {etiqueta}:{numero_linea}."
                    )
                coordenadas = [float(valor) for valor in valores[1:]]
                if any(valor < 0 or valor > 1 for valor in coordenadas):
                    raise ValueError(
                        f"Las coordenadas de {etiqueta}:{numero_linea} "
                        "deben estar normalizadas entre 0 y 1."
                    )
                clases.add(clase)
        clases_por_split[split] = clases

    for split, clases in clases_por_split.items():
        faltantes = set(EXPECTED_NAMES) - clases
        if faltantes:
            etiquetas_faltantes = ", ".join(EXPECTED_NAMES[clase] for clase in sorted(faltantes))
            raise ValueError(
                f"El split '{split}' no contiene anotaciones para: {etiquetas_faltantes}."
            )
    return configuracion


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Entrena YOLO-seg para segmentar fruto y daño."
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=Path(__file__).parent / "datasets" / "fruit_damage" / "data.yaml",
    )
    parser.add_argument("--model", default="yolo11n-seg.pt")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--device", default=None, help="Por ejemplo: cpu o 0 para la GPU.")
    args = parser.parse_args()

    validar_dataset(args.data.resolve())

    try:
        clase_yolo = import_module("ultralytics").YOLO
    except ImportError as error:
        raise SystemExit(
            "Falta Ultralytics/PyTorch. Instala backend/requirements-yolo.txt "
            "en un entorno Python compatible con PyTorch."
        ) from error

    modelo = clase_yolo(args.model)
    opciones: dict[str, Any] = {
        "data": str(args.data.resolve()),
        "epochs": args.epochs,
        "imgsz": args.imgsz,
        "batch": args.batch,
        "project": str(Path(__file__).parent / "runs" / "segment"),
        "name": "fruit-damage",
        "exist_ok": True,
    }
    if args.device:
        opciones["device"] = args.device
    modelo.train(**opciones)

    salida = Path(__file__).parent / "runs" / "segment" / "fruit-damage" / "weights" / "best.pt"
    print(f"Entrenamiento completado. Pesos: {salida}")
    print(
        "Copia best.pt a backend/models/best.pt o configura "
        "ESCALA_YOLO_MODEL con la ruta de los pesos."
    )


if __name__ == "__main__":
    main()
