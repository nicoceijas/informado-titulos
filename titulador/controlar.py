"""Capa 3: control. Si el título trae un nombre o una cifra que no está en las notas, se descarta."""
import re
import unicodedata

PALABRA = re.compile(r"[\wÁÉÍÓÚÜÑáéíóúüñ$%.,'-]+")
CIFRA = re.compile(r"\d[\d.,]*")
RELATIVA = re.compile(
    r"\b(hoy|ayer|mañana|anoche|anteayer|pasado mañana|"
    r"(este|esta|el próximo|la próxima) (lunes|martes|miércoles|jueves|viernes|sábado|domingo|semana|mes|fin de semana))\b",
    re.IGNORECASE,
)


def _norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def controlar(titulo, texto_notas):
    """Devuelve (ok, motivos)."""
    motivos = []
    if not titulo or not titulo.strip():
        return False, ["vacío"]
    base = _norm(texto_notas)
    palabras = titulo.split()
    if not 4 <= len(palabras) <= 18:
        motivos.append(f"largo: {len(palabras)} palabras")
    rel = RELATIVA.search(titulo)
    if rel:
        motivos.append(f"fecha relativa: {rel.group(0)}")
    if "?" in titulo or "!" in titulo:
        motivos.append("pregunta o exclamación")
    for i, w in enumerate(palabras):
        limpia = w.strip(" .,:;\"'“”‘’«»()¿¡")
        if not limpia:
            continue
        previa = palabras[i - 1] if i else ""
        inicio_frase = i == 0 or previa.endswith((":", ".", "«", "“"))
        if CIFRA.fullmatch(limpia.replace("%", "")):
            if _norm(limpia.rstrip(".,")) not in base:
                motivos.append(f"cifra que no está en las notas: {limpia}")
        elif limpia[0].isupper() and not inicio_frase and len(limpia) > 1:
            if _norm(limpia) not in base:
                motivos.append(f"nombre que no está en las notas: {limpia}")
    return not motivos, motivos
