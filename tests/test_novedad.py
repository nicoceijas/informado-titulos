"""Regla de «hecho nuevo» para rehacer títulos (16/12)."""
from datetime import datetime, timedelta, timezone

from titulador.novedad import Idf, hay_hecho_nuevo

T0 = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def nota(i, diario, titulo, bajada=""):
    return {"id": i, "diario": diario, "titulo": titulo, "bajada": bajada}


FOTO = [nota("a", "clarin", "El Gobierno enfrenta la última licitación de deuda del año por $14 billones"),
        nota("b", "infobae", "El Tesoro buscará refinanciar mañana vencimientos de deuda por $15 billones")]
RELLENO = [nota(f"r{k}", "perfil", t) for k, t in enumerate([
    "Boca venció a River en el superclásico", "El papa visitó Turquía", "Llueve en el AMBA",
    "Paro de colectivos en el conurbano", "El dólar blue subió", "Milei viajó a Mar del Plata"])]
IDF = Idf(FOTO + RELLENO)
GENERADO = (T0 - timedelta(hours=3)).isoformat()


def test_resultado_con_dos_diarios_rehace():
    nuevas = [nota("c", "ambito", "El Tesoro logró renovar el 91% de los vencimientos y convalidó tasas más altas"),
              nota("d", "lanacion", "Licitación: el Gobierno logró renovar el 91% de los vencimientos con tasas más altas")]
    assert hay_hecho_nuevo(FOTO + nuevas, FOTO, IDF, GENERADO, T0)


def test_un_solo_diario_no_rehace():
    nuevas = [nota("c", "ambito", "Deuda: el Tesoro logró un rollover del 91% y debió convalidar tasas más altas")]
    assert not hay_hecho_nuevo(FOTO + nuevas, FOTO, IDF, GENERADO, T0)


def test_repetir_lo_mismo_no_rehace():
    nuevas = [nota("c", "perfil", "El Gobierno enfrenta la última licitación de deuda del año"),
              nota("d", "popular", "El Tesoro busca refinanciar vencimientos de deuda por $15 billones")]
    assert not hay_hecho_nuevo(FOTO + nuevas, FOTO, IDF, GENERADO, T0)


def test_freno_de_45_minutos():
    nuevas = [nota("c", "ambito", "Deuda: el Tesoro logró un rollover del 91%"),
              nota("d", "lanacion", "Licitación de deuda: el Gobierno logró renovar el 91%")]
    assert not hay_hecho_nuevo(FOTO + nuevas, FOTO, IDF, (T0 - timedelta(minutes=20)).isoformat(), T0)


def test_notas_viejas_fuera_de_la_foto_no_cuentan_como_nuevas():
    vieja = nota("v", "cronista", "Logró algo distinto el Ministerio de Economía en otro tema")
    assert not hay_hecho_nuevo(FOTO + [vieja], FOTO, IDF, GENERADO, T0, vistos=["a", "b", "v"])
