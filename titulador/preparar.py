"""Capa 1: preparar las pistas para el modelo, sin decidir nada.

Con spaCy (análisis sintáctico de español) marca en cada titular:
- los nombres propios que aparecen,
- si cuenta un hecho (tiene un verbo conjugado y no es una pregunta, una lista ni
  una nota de servicio) o si parece un derivado («Cómo…», «Los 20 consejos…»).

Después cuenta en cuántos diarios aparece cada nombre, marca las notas del
origen del tema (las primeras 24 horas) y las de tapa, y ordena las notas por
un puntaje simple. Todo eso son pistas: la decisión la toma el modelo.
"""
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timedelta

import spacy

_NLP = None

DERIVADO = re.compile(
    r"^\s*(¿\s*)?("
    r"c[oó]mo|qu[eé]|qui[eé]n(es)?|cu[aá]l(es)?|cu[aá]ndo|cu[aá]nto(s)?|d[oó]nde|por qu[eé]|para qu[eé]|"
    r"a qu[eé]|las? \d+|los? \d+|\d+ (claves|consejos|frases|datos|fotos|cosas|razones|motivos|operaciones)|"
    r"video|fotos|galer[ií]a|en vivo|minuto a minuto|perfil"
    r")\b",
    re.IGNORECASE,
)
SERVICIO = re.compile(r"c[oó]mo ver|d[oó]nde ver|a qu[eé] hora|formaciones|minuto a minuto|en vivo", re.IGNORECASE)


def nlp():
    global _NLP
    if _NLP is None:
        _NLP = spacy.load("es_core_news_md")
    return _NLP


def normalizar(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def nombres_propios(doc):
    """Entidades de spaCy más tiras de nombres propios (los titulares confunden al NER)."""
    vistos = {}
    for ent in doc.ents:
        if ent.label_ in ("PER", "ORG", "LOC", "MISC") and len(ent.text) > 2:
            vistos[normalizar(ent.text)] = ent.text.strip(" .,:;\"'“”‘’")
    tira = []
    for tok in list(doc) + [None]:
        if tok is not None and tok.pos_ == "PROPN" and tok.i > 0:
            tira.append(tok.text)
            continue
        if tira:
            t = " ".join(tira)
            if len(t) > 2:
                vistos.setdefault(normalizar(t), t)
            tira = []
    return vistos


VERBOS_GENERICOS = {"ser", "estar", "haber", "tener", "ir", "poder", "deber", "hacer", "dar", "ver",
                    "saber", "querer", "quedar", "seguir", "llegar", "pasar", "volver"}


def verbo_conjugado(tokens):
    for tok in tokens:
        if tok.pos_ in ("VERB", "AUX") and "Fin" in tok.morph.get("VerbForm"):
            return tok
    return None


def verbo_del_hecho(doc):
    """Primer verbo conjugado con significado propio (para contar qué hecho repiten los diarios)."""
    for tok in doc:
        if tok.pos_ == "VERB" and "Fin" in tok.morph.get("VerbForm") and tok.lemma_.lower() not in VERBOS_GENERICOS:
            return tok.lemma_.lower()
    return None


def tipo_de_nota(titulo, doc):
    if SERVICIO.search(titulo) or DERIVADO.match(titulo) or titulo.strip().endswith("?"):
        return "derivado"
    if ":" in titulo:
        corte = len(titulo.split(":", 1)[0])
        antes = [t for t in doc if t.idx < corte]
        despues = titulo.split(":", 1)[1]
        if verbo_conjugado(antes) is None and (DERIVADO.match(despues) or SERVICIO.search(despues)):
            return "derivado"
    return "hecho" if verbo_conjugado(doc) is not None else "otro"


def _fecha(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def preparar(historia, max_centrales=8, max_otras=4):   # 15/12, rama corta: 4 «otras» en lugar de 10
    notas = historia["notas"]
    docs = list(nlp().pipe(n["titulo"] for n in notas))
    diarios_por_nombre = defaultdict(set)
    diarios_por_verbo = defaultdict(set)
    forma = {}
    marcadas = []
    for n, doc in zip(notas, docs):
        texto_bajada = n.get("bajada") or ""
        nombres = nombres_propios(doc)
        if texto_bajada:
            nombres.update({k: v for k, v in nombres_propios(nlp()(texto_bajada[:200])).items() if k not in nombres})
        for k, v in nombres.items():
            diarios_por_nombre[k].add(n["diario"])
            forma.setdefault(k, v)
        verbo = verbo_del_hecho(doc)
        if verbo:
            diarios_por_verbo[verbo].add(n["diario"])
        marcadas.append({
            **n,
            "tipo": tipo_de_nota(n["titulo"], doc),
            "verbo": verbo,
            "nombres": list(nombres),
        })

    n_diarios = len({n["diario"] for n in notas})
    umbral = max(2, round(0.4 * n_diarios))
    candidatos = sorted(
        (k for k, ds in diarios_por_nombre.items() if len(ds) >= umbral),
        key=lambda k: (-len(diarios_por_nombre[k]), -len(k)),
    )
    principales = []
    for k in candidatos:  # «Estero» sobra si ya está «Santiago del Estero» con los mismos diarios
        if any(k in otro and diarios_por_nombre[k] <= diarios_por_nombre[otro] for otro in principales):
            continue
        principales.append(k)
    principales = principales[:6]

    # Origen: las primeras 24 h desde la primera nota que nombra al protagonista del tema
    # (así una nota ajena que se coló primero no marca el comienzo).
    clave = principales[:2]
    con_clave = [m for m in marcadas if any(k in m["nombres"] for k in clave)] or marcadas
    inicio = min(_fecha(m["fecha"]) for m in con_clave)
    for m in marcadas:
        m["origen"] = timedelta(0) <= _fecha(m["fecha"]) - inicio <= timedelta(hours=24) and m in con_clave

    # Verbos que repiten varios diarios: el hecho que todos cuentan
    verbos_fuertes = {v for v, ds in diarios_por_verbo.items() if len(ds) >= max(2, round(0.3 * n_diarios))}

    def puntaje(m):
        p = 0
        p += {"hecho": 2, "otro": 0, "derivado": -3}[m["tipo"]]
        p += 2 if m["origen"] else 0
        p += 1 if m["tapa"] else 0
        p += 2 if m["verbo"] in verbos_fuertes else 0
        p += min(2, sum(1 for k in m["nombres"] if k in principales))
        return p

    for m in marcadas:
        m["puntaje"] = puntaje(m)
    orden = sorted(marcadas, key=lambda m: (-m["puntaje"], m["fecha"]))

    # Sin repetir titulares casi iguales
    centrales, otras, vistos = [], [], set()
    for m in orden:
        clave = normalizar(m["titulo"])[:60]
        if clave in vistos:
            continue
        vistos.add(clave)
        if len(centrales) < max_centrales and m["tipo"] != "derivado":
            centrales.append(m)
        elif len(otras) < max_otras:
            otras.append(m)

    return {
        "id": historia["id"],
        "seccion": historia["seccion"],
        "n_notas": len(notas),
        "n_diarios": n_diarios,
        "nombres": [(forma[k], len(diarios_por_nombre[k])) for k in principales],
        "verbos": sorted(((v, len(diarios_por_verbo[v])) for v in verbos_fuertes), key=lambda x: -x[1]),
        "centrales": centrales,
        "otras": otras,
        "texto_completo": " ".join(n["titulo"] + " " + (n.get("bajada") or "") for n in notas),
    }
