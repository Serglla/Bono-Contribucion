"""Formato de números de sorteo: UN solo lugar que decide cómo se muestran.

Los números de los sorteos SEMANAL / MENSUAL / FINAL son de 4 cifras (0012).
Los del sorteo CONTADO son de 3 cifras (012). Antes esta regla estaba copiada
en cinco lugares y cada vez que se olvidaba uno aparecía un "0012" de más.

Uso en Python:   formato_numero(12, s.tipo)      -> "012" si es CONTADO
Uso en Jinja:    {{ n | numero_sorteo(sorteo.tipo) }}
                 {{ ancho_numero(sorteo.tipo) }}  -> 3 ó 4
"""


def _tipo_str(tipo) -> str:
    # Acepta el enum TipoSorteo, su .value o un string suelto.
    return str(getattr(tipo, "value", tipo) or "").upper()


def ancho_numero(tipo) -> int:
    """Cantidad de cifras con que se muestra un número de ese tipo de sorteo."""
    return 3 if _tipo_str(tipo) == "CONTADO" else 4


def formato_numero(numero, tipo=None) -> str:
    """Número con ceros a la izquierda según el tipo de sorteo.

    Si viene con más cifras de las que corresponden (p. ej. "0012" para un
    CONTADO) se queda con las últimas: 012.
    """
    if numero is None or numero == "":
        return ""
    ancho = ancho_numero(tipo)
    return str(numero).strip().zfill(ancho)[-ancho:]
