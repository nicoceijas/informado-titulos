"""Titulador en producción: qué se titula y qué se copia (sin llamar al modelo)."""
import json
import subprocess
import sys
from pathlib import Path

from titulador import produccion
from titulador.produccion import huella, planear, visibles


def nota(i, fecha="2026-12-04T10:00:00+00:00"):
    return {"id": i, "diario": "clarin", "titulo": f"Nota {i}", "bajada": "", "fecha": fecha}


def actual(historias, generado="2026-12-04T12:00:00+00:00"):
    temas = [{"id": h["id"], "notas": [nota(n) for n in h["notas"]]} for h in historias]
    hs = [{"id": h["id"], "temas": [h["id"]], "seccion": "politica", "titulo": h.get("rotulo", "A, B y C"), "ultimo": "x", "puntaje": 1}
          for h in historias]
    ids = [h["id"] for h in historias]
    return {"generado": generado, "temas": temas, "historias": hs,
            "semana": {"propuestos": ids[:1], "afuera": ids[1:2]}, "hoy": {"historias": ids[2:3]}}


def test_visibles_en_orden_sin_repetir():
    a = actual([{"id": "a", "notas": ["1"]}, {"id": "b", "notas": ["2"]}, {"id": "c", "notas": ["3"]}, {"id": "d", "notas": ["4"]}])
    assert visibles(a) == ["a", "c", "b"]


def test_misma_huella_se_copia_aunque_cambie_el_id():
    a1 = actual([{"id": "a", "notas": ["1", "2"]}])
    tits, pend, hs = planear(a1, None)
    assert pend == ["a"] and tits == {}
    previo = {"titulos": {"a": {"titulo": "Pasó algo", "huella": huella(hs["a"])}}}
    a2 = actual([{"id": "z", "notas": ["2", "1"]}])
    tits, pend, _ = planear(a2, previo)
    assert pend == [] and tits["z"]["titulo"] == "Pasó algo"


def test_notas_nuevas_dejan_el_anterior_hasta_rehacerlo():
    a1 = actual([{"id": "a", "notas": ["1"]}])
    _, _, hs = planear(a1, None)
    previo = {"titulos": {"a": {"titulo": "Pasó algo", "huella": huella(hs["a"])}}}
    tits, pend, _ = planear(actual([{"id": "a", "notas": ["1", "2"]}]), previo)
    assert pend == ["a"] and tits["a"]["titulo"] == "Pasó algo" and tits["a"]["desactualizado"]


def test_vuelta_completa_con_modelo_simulado(tmp_path, monkeypatch):
    a = actual([{"id": "a", "notas": ["1"]}, {"id": "b", "notas": ["2"]}])
    (tmp_path / "actual.json").write_text(json.dumps(a))

    def falso(hist, modelo):
        ok = hist["id"] == "a"
        return {"titulo": "El Gobierno anunció algo" if ok else None, "propuesto": "El Gobierno anunció algo",
                "hecho_central": "x", "control_ok": ok, "control_motivos": [] if ok else ["nombre que no está en las notas: Pepe"],
                "rotulo": hist["titulo_actual"], "rotulo_actual": hist["titulo_actual"], "huella": huella(hist),
                "n_notas": 1, "n_diarios": 1, "seccion": "politica", "generado": "2026-12-04T12:05:00+00:00",
                "segundos": 1, "modelo": modelo}, None
    monkeypatch.setattr(produccion, "titular_una", falso)
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path / "actual.json"), str(tmp_path / "sal"), "--registro", str(tmp_path / "reg")])
    produccion.main()
    t = json.loads((tmp_path / "sal" / "titulos.json").read_text())
    assert t["titulos"]["a"]["titulo"] == "El Gobierno anunció algo"
    assert t["titulos"]["b"]["titulo"] is None and t["estadisticas"]["descartados_esta_vuelta"] == 1
    assert t["pendientes"] == []
    lineas = next((tmp_path / "reg").glob("*.jsonl")).read_text().splitlines()
    assert len(lineas) == 2 and json.loads(lineas[0])["rotulo"] == "A, B y C"
