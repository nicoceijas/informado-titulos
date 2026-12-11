"""Redacción: el proveedor de Google, que usa la evaluación (repositorio informado-evaluacion)."""
from titulador.redactar import MODELO_GOOGLE, armar_cuerpo, destino


def test_google_usa_su_direccion_y_puede_unir_las_instrucciones():
    url, enc, modelo = destino({"PROVEEDOR": "google", "GEMINI_API_KEY": "g"})
    assert url.startswith("https://generativelanguage.googleapis.com/") and enc["Authorization"] == "Bearer g"
    assert modelo == MODELO_GOOGLE
    prep = {"seccion": "politica", "n_notas": 1, "n_diarios": 1, "nombres": [], "verbos": [], "otras": [],
            "centrales": [{"diario": "clarin", "fecha": "2026-12-10T10:00", "titulo": "Pasó algo", "bajada": ""}]}
    unido = armar_cuerpo(prep, 0.2, modelo, sistema="Sos editor.", unir_sistema=True)
    assert len(unido["messages"]) == 1 and unido["messages"][0]["content"].startswith("Sos editor.")
