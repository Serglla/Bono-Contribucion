"""Formato de números de sorteo (app/formato.py): 4 cifras, CONTADO 3."""
from app.formato import formato_numero, ancho_numero
from app.models import TipoSorteo


def test_contado_tres_cifras():
    assert formato_numero(12, TipoSorteo.CONTADO) == "012"
    assert formato_numero("0012", "CONTADO") == "012"
    assert ancho_numero(TipoSorteo.CONTADO) == 3


def test_resto_cuatro_cifras():
    for t in (TipoSorteo.SEMANAL, TipoSorteo.MENSUAL, TipoSorteo.FINAL, None):
        assert formato_numero(12, t) == "0012"
        assert ancho_numero(t) == 4
    assert formato_numero("573", "mensual") == "0573"


def test_vacio():
    assert formato_numero(None, "CONTADO") == ""
    assert formato_numero("", None) == ""


def test_filtro_jinja():
    from app.templates_config import templates
    t = templates.env.from_string("{{ n | numero_sorteo(tipo) }}|{{ ancho_numero(tipo) }}")
    assert t.render(n="0012", tipo=TipoSorteo.CONTADO) == "012|3"
    assert t.render(n=12, tipo=TipoSorteo.MENSUAL) == "0012|4"
