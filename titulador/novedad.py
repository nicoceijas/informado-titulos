"""Cuándo rehacer un título: la regla de «hecho nuevo» (16/12/2026).

Medida en informado-procesamiento (evaluacion/temas/reglas_titulos.py, 11/12): con este módulo y umbral 0,30,
131 títulos por día y 4 % de títulos vencidos, contra 647 y 0 % de rehacer con cualquier cambio y 132 y 7 %
de rehacer con 30 % de notas nuevas (las 12 primeras historias de Hoy).

Un título se rehace cuando entran a la historia al menos 2 notas «novedosas» de 2 diarios distintos que
cuentan lo mismo entre sí. Una nota es novedosa frente a las notas con que se tituló (la «foto») si:
  - se les parece poco (coseno TF-IDF sin nombres propios menor que UMBRAL), o
  - trae un nombre propio que no estaba, o
  - trae un verbo de desenlace que no estaba (murió, renunció, aprobó, ganó, logró, renovó…).
Freno: no más de un título cada 45 minutos por historia.
"""
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime

UMBRAL = 0.30
FRENO_MINUTOS = 45
MIN_DIARIOS = 2

DESENLACE = ["murio", "murieron", "fallecio", "renuncio", "renunciaron", "aprobo", "aprobaron", "aprobada",
             "aprobado", "sanciono", "sancionaron", "promulgo", "gano", "ganaron", "perdio", "perdieron",
             "empataron", "empato", "condeno", "condenaron", "condenado", "condenada", "detuvieron", "detenido",
             "detenida", "suspendio", "suspendieron", "suspendido", "se cayo", "rechazo", "rechazaron", "veto",
             "vetaron", "fue reelecto", "fue reelegido", "reeligio", "eligio", "asumio", "juro", "dicto",
             "fallo", "absolvio", "liberaron", "levantaron", "acordaron", "firmaron", "cerro", "clasifico",
             "elimino", "eliminado", "campeon", "renuncia", "dimision", "dimitio", "anuncio", "confirmo",
             "logro", "renovo", "adjudico", "obtuvo", "dictamino", "dictamen", "se realizo", "realizaron",
             "expulso", "deporto", "inauguro"]

VACIAS = set("""a al ante bajo con contra de del desde durante en entre hacia hasta mediante para por segun sin
sobre tras el la los las lo un una unos unas y e o u ni que se su sus le les ya no si mas muy como pero porque
cuando donde quien quienes cual cuales este esta estos estas ese esa esos esas es son fue ser hay tiene tienen
habia sera fueron ha han le lo me mi tu nos""".split())


def normalizar(t):
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def nombres(titulo):
    """Palabras con mayúscula que no abren la oración (nombres propios), de más de 3 letras."""
    palabras = re.findall(r"[\wÁÉÍÓÚÑáéíóúñü]+", titulo or "")
    return {normalizar(w) for k, w in enumerate(palabras) if k > 0 and w[:1].isupper() and len(w) > 3}


def palabras_comunes(nota):
    """Título y bajada sin nombres propios, sin palabras vacías."""
    texto = f"{nota.get('titulo', '')} {nota.get('bajada', '')}"
    salida = []
    for k, w in enumerate(re.findall(r"[\wÁÉÍÓÚÑáéíóúñü]+", texto)):
        if k > 0 and w[:1].isupper():
            continue
        w = normalizar(w)
        if len(w) > 2 and w not in VACIAS and not w.isdigit():
            salida.append(w)
    return salida


class Idf:
    """IDF sobre las notas de actual.json (todas las historias), para el coseno sin nombres."""

    def __init__(self, notas):
        df = Counter()
        for n in notas:
            df.update(set(palabras_comunes(n)))
        self.n = max(1, len(notas))
        self.df = df

    def vector(self, nota):
        tf = Counter(palabras_comunes(nota))
        v = {w: (1 + math.log(c)) * math.log((1 + self.n) / (1 + self.df.get(w, 0))) for w, c in tf.items()}
        norma = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {w: x / norma for w, x in v.items()}


def coseno(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(w, 0.0) for w, x in a.items())


def desenlaces(titulo):
    t = " " + normalizar(titulo) + " "
    return {d for d in DESENLACE if f" {d} " in t}


def hay_hecho_nuevo(notas_ahora, foto, idf, generado=None, ahora=None, umbral=UMBRAL, min_diarios=MIN_DIARIOS,
                    vistos=None):
    """notas_ahora: notas de la historia (dicts con id, diario, titulo, bajada). foto: notas con que se
    tituló (dicts con id, titulo y, si hay, bajada). vistos: ids de todas las notas con que se tituló
    (si no se pasan, los de la foto). generado: hora ISO del título vigente."""
    if generado and ahora:
        try:
            if (ahora - datetime.fromisoformat(generado)).total_seconds() < FRENO_MINUTOS * 60:
                return False
        except ValueError:
            pass
    vistos = set(vistos) if vistos else {n["id"] for n in foto}
    nuevas = [n for n in notas_ahora if n["id"] not in vistos]
    if not nuevas:
        return False
    vf = [idf.vector(n) for n in foto]
    nom = set().union(*(nombres(n["titulo"]) for n in foto)) if foto else set()
    des = set().union(*(desenlaces(n["titulo"]) for n in foto)) if foto else set()
    novedosas = []
    for n in nuevas:
        v = idf.vector(n)
        parecido = max((coseno(v, x) for x in vf), default=0.0)
        if parecido < umbral or (nombres(n["titulo"]) - nom) or (desenlaces(n["titulo"]) - des):
            novedosas.append((n, v))
    if len({n["diario"] for n, _ in novedosas}) < min_diarios:
        return False
    if min_diarios <= 1:
        return True
    for k, (a, va) in enumerate(novedosas):
        for b, vb in novedosas[k + 1:]:
            if a["diario"] != b["diario"] and coseno(va, vb) >= umbral:
                return True
    return False
