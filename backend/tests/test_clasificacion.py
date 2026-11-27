"""Pruebas de las escalas de severidad por fruto (límites exactos)."""
import pytest

from clasificacion import clasificar_grado, clasificar_nivel


@pytest.mark.parametrize(
    "porcentaje, grado",
    [
        (0, 0), (0.004, 0), (0.005, 1), (1, 1), (10, 1), (10.004, 1), (10.005, 2),
        (25, 2), (25.01, 3), (50, 3), (50.01, 4), (75, 4), (75.01, 5), (100, 5),
    ],
)
def test_grado_jitomate_seis_grados(porcentaje, grado):
    assert clasificar_grado(porcentaje, "jitomate") == grado


@pytest.mark.parametrize(
    "porcentaje, grado",
    [
        (0, 0), (0.004, 0), (0.005, 1), (1, 1), (10, 1), (25, 1), (25.01, 2),
        (50, 2), (50.01, 3), (75, 3), (75.01, 4), (100, 4),
    ],
)
def test_grado_aguacate_cinco_grados(porcentaje, grado):
    assert clasificar_grado(porcentaje, "aguacate") == grado


def test_sin_fruto_usa_escala_de_jitomate():
    assert clasificar_grado(20) == clasificar_grado(20, "jitomate") == 2


def test_mismo_porcentaje_distinto_grado_segun_fruto():
    # 20 % es grado 2 en jitomate (11-25 %) pero grado 1 en aguacate (1-25 %).
    assert clasificar_grado(20, "jitomate") == 2
    assert clasificar_grado(20, "aguacate") == 1


@pytest.mark.parametrize("valor, esperado", [(-5, 0), (150, 5)])
def test_valores_fuera_de_rango_se_acotan(valor, esperado):
    assert clasificar_grado(valor, "jitomate") == esperado


@pytest.mark.parametrize(
    "porcentaje, nivel",
    [(0, "sano"), (5, "leve"), (20, "leve"), (30, "moderado"), (60, "severo"), (90, "severo")],
)
def test_nivel_jitomate(porcentaje, nivel):
    assert clasificar_nivel(porcentaje, "jitomate") == nivel


@pytest.mark.parametrize(
    "porcentaje, nivel",
    [(0, "sano"), (20, "leve"), (40, "moderado"), (60, "severo"), (90, "severo")],
)
def test_nivel_aguacate(porcentaje, nivel):
    assert clasificar_nivel(porcentaje, "aguacate") == nivel


# --- CC-041: límites continuos, decimales y valores fuera de rango ----------------


from clasificacion import GRADO_MAXIMO


@pytest.mark.parametrize("porcentaje, grado", [
    (-5, 0), (0, 0), (0.4, 1), (1, 1), (10, 1), (10.004, 1), (10.01, 2), (10.5, 2), (25, 2), (25.2, 3),
    (50, 3), (50.01, 4), (75, 4), (75.01, 5), (100, 5), (130, 5),
])
def test_limites_jitomate(porcentaje, grado):
    assert clasificar_grado(porcentaje, "jitomate") == grado


@pytest.mark.parametrize("porcentaje, grado", [
    (-1, 0), (0, 0), (0.4, 1), (10.5, 1), (25, 1), (25.2, 2), (50, 2), (50.01, 3), (75, 3), (75.01, 4),
    (100, 4), (250, 4),
])
def test_limites_aguacate(porcentaje, grado):
    assert clasificar_grado(porcentaje, "aguacate") == grado


def test_sin_huecos_entre_rangos():
    # Recorre de 0 a 100 en centésimas: el grado nunca baja ni salta más de uno
    for fruto in ("jitomate", "aguacate"):
        anterior = 0
        for centesimas in range(0, 10_001):
            grado = clasificar_grado(centesimas / 100, fruto)
            assert anterior <= grado <= anterior + 1
            anterior = grado
        assert anterior == GRADO_MAXIMO[fruto]


def test_valores_invalidos_cuentan_como_cero():
    assert clasificar_grado(float("nan"), "jitomate") == 0
    assert clasificar_grado(None, "aguacate") == 0
