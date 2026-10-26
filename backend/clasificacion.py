"""Clasificación compartida de porcentajes de daño."""
import math


def clasificar_grado(porcentaje: float) -> int:
    valor = math.floor(min(100, max(0, porcentaje)) * 100 + 0.5) / 100
    if valor == 0:
        return 0
    if valor <= 10:
        return 1
    if valor <= 25:
        return 2
    if valor <= 50:
        return 3
    if valor <= 75:
        return 4
    return 5


def clasificar_nivel(porcentaje: float) -> str:
    grado = clasificar_grado(porcentaje)
    if grado == 0:
        return "sano"
    if grado <= 2:
        return "leve"
    if grado == 3:
        return "moderado"
    return "severo"
