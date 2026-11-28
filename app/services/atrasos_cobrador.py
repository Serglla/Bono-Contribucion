"""Informe de atrasos de UN cobrador en UN mes.

Responde tres preguntas sobre el mes elegido:
  1. ¿Qué números NO se cobraron ese mes?
  2. ¿Cuántas cuotas viene atrasado cada uno (al cierre del mes)?
  3. ¿Qué números son BAJA? (el socio decidió dejar de pagar: `mes_baja`. El
     número no se revende, así que la baja es definitiva y no es deuda.)

MISMO CRITERIO QUE LA HOJA DE LIQUIDACIÓN (consolidado_mes) para decidir si a
un número "se le podía cobrar" en el mes:
  - la planilla arranca a cobrarse el mes SIGUIENTE al de entrega (salvo que
    ya haya registrado cobranza ese mismo mes),
  - dado de baja en ese mes o antes → no se le cobra,
  - ya había terminado de pagar antes del mes → no se le cobra.

CUÁNTO DEBERÍA LLEVAR PAGO al cierre del mes M:
    anticipadas + meses de cobranza transcurridos (tope: pactadas)
donde los meses transcurridos se cuentan desde la planilla donde ARRANCÓ el
número (si se pasó de planilla, la de origen). Atraso = debería − pagó.

`mes_baja` no guarda año: con la campaña 2026-2027 un "2" es febrero 2027. Se
toma el primer mes con ese número desde el de entrega de la planilla (la baja
siempre ocurre durante la cobranza).

Un número que se PASÓ de planilla y ya pagó el mes en la de origen figura como
cobrado (el socio pagó). La hoja de liquidación de la planilla destino lo
cuenta como "sin cobrar" ese mes porque esa cuota no es cobranza suya: por eso
los totales de sin cobrar de la hoja pueden ser mayores que los de acá.

Solo cálculos; la pantalla y el PDF están en routers/cobranza.py.
Tests: tests/test_atrasos_cobrador.py.
"""
import json

from sqlalchemy.orm import joinedload

from .. import models
from ..tiempo import parse_periodo
from .consolidado_cobrador import MESES, pata_valor
from .liquidacion_cobranza import valor_cuota


def _ord(anio, mes):
    return int(anio) * 12 + int(mes)


def _label(o):
    """Ordinal anio*12+mes → 'Ago 2026'."""
    anio, mes = divmod(o - 1, 12)
    return f"{MESES[mes][:3]} {anio}"


def _ord_baja(mes_baja, ord_inicio):
    """Ordinal del mes de baja: el primer mes `mes_baja` después de la entrega
    de la planilla. 0 si no hay baja o el dato no sirve."""
    try:
        mb = int(mes_baja) if mes_baja else 0
    except (TypeError, ValueError):
        return 0
    if not 1 <= mb <= 12:
        return 0
    # Desde el MISMO mes de entrega: una planilla que ya cobra en su mes de
    # entrega puede tener bajas ese mes (pasó con la P4 de agosto de CARO).
    for o in range(ord_inicio, ord_inicio + 12):
        if (o - 1) % 12 + 1 == mb:
            return o
    return 0


def atrasos_mes(db, cobrador, mes, anio):
    ord_mes = _ord(anio, mes)
    planillas = (db.query(models.Planilla)
                 .filter_by(cobrador_id=cobrador.id)
                 .order_by(models.Planilla.anio, models.Planilla.mes, models.Planilla.numero)
                 .all())
    # Fecha de entrega de TODAS las planillas: un número pasado arranca a contar
    # desde su planilla de origen, que puede ser de otro cobrador.
    ord_planilla = {p.id: _ord(p.anio or anio, p.mes or 1)
                    for p in db.query(models.Planilla).all()}

    grupos = []
    bajas_mes = []
    bajas_antes = []
    rangos = {"0": 0, "1": 0, "2": 0, "3+": 0}
    tot_no_cob = 0
    tot_adeudado = 0.0
    tot_cuotas_atraso = 0

    for p in planillas:
        if _ord(p.anio or anio, p.mes or 1) > ord_mes:
            continue                       # planilla todavía no entregada
        boletas = (db.query(models.Boleta)
                   .options(joinedload(models.Boleta.talonera),
                            joinedload(models.Boleta.comprador))
                   .filter(models.Boleta.planilla_id == p.id)
                   .all())
        if not boletas:
            continue
        ord_p = _ord(p.anio or anio, p.mes or 1)

        info = []
        for b in boletas:
            try:
                h = json.loads(b.historial_cuotas) if b.historial_cuotas else {}
            except (ValueError, TypeError):
                h = {}
            pagos = []
            for v in h.values():
                per = parse_periodo(v)
                if per is None:
                    continue
                # Legacy sin año: se asume el año del mes que se mira (igual
                # que la hoja de liquidación).
                pagos.append(_ord(per[0] or anio, per[1]))
            info.append((b, pagos))

        # Planilla entregada ESTE mes: se le exige solo si ya registró cobranza.
        cobrable = ord_p < ord_mes or any(ord_mes in pg for _, pg in info)
        filas = []
        for b, pagos in info:
            ord_ini = ord_p
            if b.paso_origen_planilla_id and b.paso_origen_planilla_id in ord_planilla:
                ord_ini = min(ord_ini, ord_planilla[b.paso_origen_planilla_id])
            pactadas = int(b.cuotas_pactadas or 0)
            antic = int(b.cuotas_anticipadas or 0)
            pagas_antes = antic + sum(1 for o in pagos if o < ord_mes)
            pagas = antic + sum(1 for o in pagos if o <= ord_mes)
            if pactadas:
                pagas = min(pagas, pactadas)
            ord_b = _ord_baja(b.mes_baja, ord_ini)
            socio = b.comprador
            base = {
                "numero": b.numero_principal,
                "pata": (b.talonera.nombre if b.talonera else ""),
                "peso": pata_valor(b),
                "socio": (socio.apellido_nombre if socio else "—"),
                "direccion": (socio.direccion if socio and socio.direccion else ""),
                "telefono": (socio.telefono if socio and socio.telefono else ""),
                "pagas": pagas,
                "pactadas": pactadas,
                "planilla": p.numero,
            }

            if ord_b and ord_b <= ord_mes:
                base["mes_baja"] = _label(ord_b)
                base["faltaban"] = max(0, pactadas - pagas) if pactadas else 0
                (bajas_mes if ord_b == ord_mes else bajas_antes).append(base)
                continue
            if not cobrable:
                continue
            if pactadas and pagas_antes >= pactadas:
                continue                   # terminó de pagar antes del mes
            if ord_mes in pagos:
                continue                   # cobrado este mes

            transcurridos = max(1, ord_mes - ord_ini)
            deberia = antic + transcurridos
            if pactadas:
                deberia = min(deberia, pactadas)
            atraso = max(0, deberia - pagas)
            ultimo = max((o for o in pagos if o <= ord_mes), default=0)
            base.update({
                "deberia": deberia,
                "atraso": atraso,
                "ultimo_pago": _label(ultimo) if ultimo else ("Al comprar" if antic else "Nunca"),
                "adeudado": round(atraso * valor_cuota(b), 2),
            })
            filas.append(base)
            rangos["3+" if atraso >= 3 else str(atraso)] += 1
            tot_no_cob += 1
            tot_adeudado += base["adeudado"]
            tot_cuotas_atraso += atraso

        if filas:
            filas.sort(key=lambda f: (-f["atraso"], f["peso"], f["numero"]))
            grupos.append({
                "planilla": p.numero,
                "mes_planilla": MESES[(p.mes or 1) - 1],
                "anio_planilla": p.anio,
                "filas": filas,
                "adeudado": round(sum(f["adeudado"] for f in filas), 2),
            })

    for lista in (bajas_mes, bajas_antes):
        lista.sort(key=lambda f: (f["planilla"], f["peso"], f["numero"]))

    return {
        "cobrador": cobrador,
        "grupos": grupos,
        "bajas_mes": bajas_mes,
        "bajas_antes": bajas_antes,
        "rangos": rangos,
        "no_cobrados": tot_no_cob,
        "cuotas_atraso": tot_cuotas_atraso,
        "adeudado": round(tot_adeudado, 2),
    }
