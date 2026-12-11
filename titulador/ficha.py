"""Compara un título con la ficha de su historia."""
import unicodedata

def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").split())

def cumple(titulo, ficha):
    """Devuelve (ok, motivos). Cada grupo de «d» necesita al menos una coincidencia; nada de «n» puede aparecer."""
    t = norm(titulo)
    motivos = []
    for grupo in ficha["d"]:
        if not any(norm(p) in t for p in grupo):
            motivos.append("falta: " + "/".join(grupo[:3]))
    for p in ficha["n"]:
        if norm(p) in t:
            motivos.append("no debe: " + p)
    return not motivos, motivos
