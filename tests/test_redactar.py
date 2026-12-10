"""Capa 2: adónde se manda el pedido y cómo se lee la respuesta."""
import pytest

from titulador.redactar import MODELO_CF, armar_cuerpo, destino, extraer_json

PREP = {"seccion": "politica", "n_notas": 2, "n_diarios": 2, "nombres": [], "verbos": [],
        "centrales": [{"diario": "clarin", "fecha": "2026-12-10T10:00", "titulo": "Pasó algo", "bajada": "Detalle"}],
        "otras": []}


def test_sin_cloudflare_va_al_servidor_local_con_el_formato_forzado():
    url, enc, modelo = destino({})
    assert url.startswith("http://127.0.0.1") and modelo is None and "Authorization" not in enc
    cuerpo = armar_cuerpo(PREP, 0.2, modelo)
    assert cuerpo["response_format"]["type"] == "json_schema" and "model" not in cuerpo


def test_con_cloudflare_lleva_cuenta_clave_y_modelo():
    url, enc, modelo = destino({"PROVEEDOR": "cloudflare", "CF_CUENTA": "abc", "CF_CLAVE": "k"})
    assert url == "https://api.cloudflare.com/client/v4/accounts/abc/ai/v1/chat/completions"
    assert enc["Authorization"] == "Bearer k" and modelo == MODELO_CF
    cuerpo = armar_cuerpo(PREP, 0.2, modelo)
    assert cuerpo["model"] == MODELO_CF and "response_format" not in cuerpo
    assert cuerpo["chat_template_kwargs"] == {"enable_thinking": False} and "max_tokens" not in cuerpo
    assert '"titulo"' in cuerpo["messages"][1]["content"]


def test_el_modelo_de_cloudflare_se_cambia_con_una_variable():
    _, _, modelo = destino({"PROVEEDOR": "cloudflare", "CF_CUENTA": "a", "CF_CLAVE": "k", "CF_MODELO": "@cf/x/y"})
    assert modelo == "@cf/x/y"


@pytest.mark.parametrize("texto", [
    '{"hecho_central": "h", "contexto": [], "derivados": [], "titulo": "Pasó algo"}',
    '```json\n{"hecho_central": "h", "contexto": [], "derivados": [], "titulo": "Pasó algo"}\n```',
    'Acá va:\n{"hecho_central": "h", "titulo": "Pasó algo"}',
])
def test_extrae_el_json_aunque_venga_envuelto(texto):
    assert extraer_json(texto)["titulo"] == "Pasó algo"


@pytest.mark.parametrize("texto", ["", "sin json", '{"hecho_central": "h"}', None])
def test_rechaza_respuestas_sin_titulo(texto):
    with pytest.raises(ValueError):
        extraer_json(texto)
