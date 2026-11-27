"""Clasificación del daño: única fuente de verdad del grado en el backend.

El grado se calcula siempre a partir del fruto y del porcentaje de daño, con límites continuos
(sin huecos entre rangos, aunque el porcentaje tenga decimales):

- Jitomate (Grado 0 a 5): = 0 → 0 · (0, 10] → 1 · (10, 25] → 2 · (25, 50] → 3 · (50, 75] → 4 · (75, 100] → 5
- Aguacate (Grado 0 a 4): = 0 → 0 · (0, 25] → 1 · (25, 50] → 2 · (50, 75] → 3 · (75, 100] → 4

Antes de comparar, el porcentaje se acota a [0, 100] y se redondea a 2 decimales, la misma
precisión con la que se guarda (`NUMERIC(5,2)`) y se muestra: así el grado siempre coincide con el
porcentaje que ve el investigador. El frontend replica esta función en `src/dominio/grados.ts`.
Si no se indica el fruto se usa la escala del jitomate.
"""
import math

# Límite superior (inclusive) de cada grado, empezando en el grado 1.
LIMITES_GRADO = {
    "jitomate": (10, 25, 50, 75),
    "aguacate": (25, 50, 75),
}
GRADO_MAXIMO = {fruto: len(limites) + 1 for fruto, limites in LIMITES_GRADO.items()}


def normalizar_porcentaje(porcentaje: float) -> float:
    """Acota a [0, 100] (valores inválidos cuentan como 0) y redondea a 2 decimales."""
    try:
        valor = float(porcentaje)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(valor):
        return 0.0
    return math.floor(min(100.0, max(0.0, valor)) * 100 + 0.5) / 100


def clasificar_grado(porcentaje: float, fruto: str | None = None) -> int:
    valor = normalizar_porcentaje(porcentaje)
    if valor == 0:
        return 0
    limites = LIMITES_GRADO.get(fruto or "jitomate", LIMITES_GRADO["jitomate"])
    for grado, limite in enumerate(limites, start=1):
        if valor <= limite:
            return grado
    return len(limites) + 1


def clasificar_nivel(porcentaje: float, fruto: str | None = None) -> str:
    """Dato interno heredado (columna `analisis.nivel`). Ya no se muestra en la plataforma:
    la escala oficial es el grado. Se conserva porque la columna es obligatoria en la base."""
    grado = clasificar_grado(porcentaje, fruto)
    if grado == 0:
        return "sano"
    if (fruto or "jitomate") == "aguacate":
        return ("leve", "moderado", "severo", "severo")[grado - 1]
    return ("leve", "leve", "moderado", "severo", "severo")[grado - 1]
