"""Evaluación: fichas, resumen y el proveedor de Google."""
import json
from pathlib import Path

from titulador.evaluar import resumir
from titulador.ficha import cumple
from titulador.redactar import MODELO_GOOGLE, armar_cuerpo, destino

FICHA = {"c": "c999", "t": "hecho", "h": "Murió X", "d": [["palhinha"], ["muri", "falleci"]], "n": ["como ver"]}


def test_ficha_pide_un_dato_de_cada_grupo_sin_tildes_ni_mayusculas():
    assert cumple("Falleció Palhinha, ídolo de San Pablo", FICHA)[0]
    ok, motivos = cumple("Palhinha, ídolo de San Pablo", FICHA)
    assert not ok and motivos == ["falta: muri/falleci"]


def test_ficha_rechaza_lo_que_no_puede_decir():
    ok, motivos = cumple("Murió Palhinha: cómo ver el homenaje", FICHA)
    assert not ok and motivos == ["no debe: como ver"]


def test_resumen_y_objetivo():
    bien = {"tipo": "hecho", "cumple": True, "cumple_ficha": True, "control_ok": True, "inventado": False}
    mal = {"tipo": "hecho", "cumple": False, "cumple_ficha": False, "control_ok": False, "inventado": True}
    res = resumir([bien] * 9 + [mal])
    assert res["cumplen"] == 0.9 and res["inventados"] == 1 and not res["alcanza_objetivo"]
    assert resumir([bien] * 10)["alcanza_objetivo"]


def test_google_usa_su_direccion_y_puede_unir_las_instrucciones():
    url, enc, modelo = destino({"PROVEEDOR": "google", "GEMINI_API_KEY": "g"})
    assert url.startswith("https://generativelanguage.googleapis.com/") and enc["Authorization"] == "Bearer g"
    assert modelo == MODELO_GOOGLE
    prep = {"seccion": "politica", "n_notas": 1, "n_diarios": 1, "nombres": [], "verbos": [], "otras": [],
            "centrales": [{"diario": "clarin", "fecha": "2026-12-10T10:00", "titulo": "Pasó algo", "bajada": ""}]}
    unido = armar_cuerpo(prep, 0.2, modelo, sistema="Sos editor.", unir_sistema=True)
    assert len(unido["messages"]) == 1 and unido["messages"][0]["content"].startswith("Sos editor.")


def test_conjunto_y_fichas_coinciden():
    raiz = Path(__file__).resolve().parent.parent / "evaluacion"
    casos = {h["caso"] for h in json.loads((raiz / "conjunto.json").read_text(encoding="utf-8"))}
    fichas = {json.loads(l)["c"] for l in (raiz / "fichas.jsonl").read_text(encoding="utf-8").splitlines() if l}
    assert casos == fichas and len(casos) == 150
