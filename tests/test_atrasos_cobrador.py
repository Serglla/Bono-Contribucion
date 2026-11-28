"""Informe de atrasos del cobrador (services/atrasos_cobrador.py).

Usa el MISMO escenario que test_consolidado_cobrador (cobradora MABEL):
  P1 (jul 2026): A paga ago+sep · B (PATA 2) paga ago, sep nada · C (PATA 0)
                 ago nada, paga sep · D baja en agosto · E 2 cuotas, terminó en ago
                 · G pagó ago acá y se pasó a P2
  P2 (sep 2026): G (pagó sep) · F nunca pagó
"""
import _entorno
from fastapi.testclient import TestClient

from app import auth
from app.main import app
from app.services.atrasos_cobrador import atrasos_mes
from test_consolidado_cobrador import _armar


def _nums(d):
    return [f["numero"] for g in d["grupos"] for f in g["filas"]]


def test_agosto():
    db, cob = _armar()
    d = atrasos_mes(db, cob, 8, 2026)
    # Solo C no pagó en agosto (P2 todavía no estaba entregada).
    assert _nums(d) == [3]
    c = d["grupos"][0]["filas"][0]
    assert (c["pagas"], c["deberia"], c["atraso"]) == (1, 2, 1)
    assert c["adeudado"] == 10000 and c["ultimo_pago"] == "Al comprar"
    # D se dio de baja en agosto: figura como baja, no como deuda.
    assert [f["numero"] for f in d["bajas_mes"]] == [4] and d["bajas_antes"] == []
    assert d["bajas_mes"][0]["faltaban"] == 8
    assert d["no_cobrados"] == 1 and d["adeudado"] == 10000
    db.close()


def test_septiembre():
    db, cob = _armar()
    d = atrasos_mes(db, cob, 9, 2026)
    # B (P1) no pagó sep; F (P2, entregada en sep pero que ya cobró) tampoco.
    # E terminó de pagar, A/C/G pagaron.
    assert _nums(d) == [2, 7]
    b = d["grupos"][0]["filas"][0]
    assert (b["pagas"], b["deberia"], b["atraso"], b["adeudado"]) == (2, 3, 1, 30000)
    assert b["ultimo_pago"] == "Ago 2026"
    f = d["grupos"][1]["filas"][0]
    assert (f["pagas"], f["deberia"], f["atraso"]) == (1, 2, 1)
    assert d["rangos"] == {"0": 0, "1": 2, "2": 0, "3+": 0}
    assert d["adeudado"] == 45000 and d["cuotas_atraso"] == 2
    # La baja de agosto pasa a "meses anteriores".
    assert d["bajas_mes"] == [] and [x["numero"] for x in d["bajas_antes"]] == [4]
    db.close()


def test_atraso_se_acumula():
    # En noviembre B sigue sin pagar desde agosto: 1 + 4 meses = 5 debería, pagó 2.
    db, cob = _armar()
    d = atrasos_mes(db, cob, 11, 2026)
    b = next(f for g in d["grupos"] for f in g["filas"] if f["numero"] == 2)
    assert (b["deberia"], b["atraso"]) == (5, 3)
    assert d["rangos"]["3+"] >= 1
    db.close()


def test_pantallas():
    db, cob = _armar()
    c = TestClient(app)
    c.cookies.update({"access_token": "Bearer " + auth.create_access_token({"sub": "tester"})})
    r = c.get(f"/cobranza/consolidado/{cob.id}/atrasos?mes=9&anio=2026")
    assert r.status_code == 200 and "INFORME DE ATRASOS" in r.text and "0007" in r.text
    r = c.get(f"/cobranza/consolidado/{cob.id}/atrasos")       # último mes liquidado
    assert r.status_code == 200
    r = c.get(f"/cobranza/consolidado/{cob.id}/atrasos.pdf?mes=9&anio=2026")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    db.close()
