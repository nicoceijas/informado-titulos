"""Evaluación: fichas, resumen y conjunto."""
import json
from pathlib import Path

from titulador.evaluar import resumir
from titulador.ficha import cumple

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


def test_conjunto_y_fichas_coinciden():
    raiz = Path(__file__).resolve().parent.parent / "evaluacion"
    casos = {h["caso"] for h in json.loads((raiz / "conjunto.json").read_text(encoding="utf-8"))}
    fichas = {json.loads(l)["c"] for l in (raiz / "fichas.jsonl").read_text(encoding="utf-8").splitlines() if l}
    assert casos == fichas and len(casos) == 150
