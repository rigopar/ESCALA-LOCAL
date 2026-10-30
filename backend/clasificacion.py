"""Clasificación compartida de porcentajes de daño.

Cada fruto tiene su propia escala de severidad:

- Jitomate (6 grados): 0 %, 1-10 %, 11-25 %, 26-50 %, 51-75 %, 76-100 %.
- Aguacate (5 grados): 0 %, 1-25 %, 26-50 %, 51-75 %, 76-100 %.

Si no se indica el fruto se usa la escala del jitomate, como hasta ahora.
"""
import math

# Límite superior (inclusive) de cada grado, empezando en el grado 1.
LIMITES_GRADO = {
    "jitomate": (10, 25, 50, 75),
    "aguacate": (25, 50, 75),
}


def _redondear(porcentaje: float) -> float:
    return math.floor(min(100, max(0, porcentaje)) * 100 + 0.5) / 100


def clasificar_grado(porcentaje: float, fruto: str | None = None) -> int:
    valor = _redondear(porcentaje)
    if valor == 0:
        return 0
    limites = LIMITES_GRADO.get(fruto or "jitomate", LIMITES_GRADO["jitomate"])
    for grado, limite in enumerate(limites, start=1):
        if valor <= limite:
            return grado
    return len(limites) + 1


def clasificar_nivel(porcentaje: float, fruto: str | None = None) -> str:
    """Nivel textual: sano, leve, moderado o severo.

    Jitomate: grados 1-2 leve, 3 moderado, 4-5 severo.
    Aguacate: grado 1 leve, 2 moderado, 3-4 severo.
    """
    grado = clasificar_grado(porcentaje, fruto)
    if grado == 0:
        return "sano"
    if (fruto or "jitomate") == "aguacate":
        return ("leve", "moderado", "severo", "severo")[grado - 1]
    return ("leve", "leve", "moderado", "severo", "severo")[grado - 1]
