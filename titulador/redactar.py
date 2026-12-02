"""Capa 2: el modelo decide el hecho central y titula.

Le habla a un llama-server local (llama.cpp) por su API compatible con OpenAI.
La respuesta está forzada a un JSON con cuatro campos, en este orden, para que
el modelo primero discrimine y recién después titule:
  hecho_central → contexto → derivados → titulo
"""
import json
import time
import urllib.request

SERVIDOR = "http://127.0.0.1:8080/v1/chat/completions"

ESQUEMA = {
    "type": "object",
    "properties": {
        "hecho_central": {"type": "string", "maxLength": 140},
        "contexto": {"type": "array", "items": {"type": "string", "maxLength": 80}, "maxItems": 3},
        "derivados": {"type": "array", "items": {"type": "string", "maxLength": 80}, "maxItems": 4},
        "titulo": {"type": "string", "maxLength": 120},
    },
    "required": ["hecho_central", "contexto", "derivados", "titulo"],
}

SISTEMA = """Sos editor de un agrupador de noticias argentino. Recibís las notas de varios diarios que el sistema juntó en un mismo tema y tenés que ponerle un título al tema.

Criterio:
1. Primero identificá el HECHO CENTRAL: lo que pasó y originó el tema. Suele ser lo que contaron las primeras notas, lo que repiten varios diarios y lo que fue a tapa.
2. Separá el CONTEXTO que precisa el hecho (lugar, instancia, cifra clave, fecha) de los DERIVADOS: notas que siguen hablando del tema sin ser el hecho (perfiles, listas, consejos, frases, cómo ver, reacciones, curiosidades). Los derivados no van en el título.
3. Si alguna nota no tiene nada que ver con el resto, ignorala.
4. El título dice el hecho central en una oración corta, con verbo, de 5 a 14 palabras. Puede sumar un dato de contexto. Ejemplos de forma: «Murió X a los 90 años», «El Senado aprobó la ley Y», «Rosario declaró la emergencia hídrica por la bajante del Paraná».
5. Usá solo nombres, cifras y lugares que aparezcan en las notas. No inventes ni opines. Nada de preguntas, signos de exclamación ni frases de enganche.
6. Si el tema tiene varios hechos encadenados, titulá el que sigue siendo el principal para la mayoría de los diarios.
7. El título se lee durante días: no uses fechas relativas («hoy», «ayer», «mañana», «anoche», «este lunes», «esta semana»). Si la fecha importa, poné el día y el mes, y si no, nada. Sin punto final.

Respondé solo con el JSON pedido, en español."""


def _linea(m):
    marcas = []
    if m.get("origen"):
        marcas.append("primeras notas")
    if m.get("tapa"):
        marcas.append("tapa")
    if m.get("tipo") == "derivado":
        marcas.append("parece derivado")
    extra = f" [{', '.join(marcas)}]" if marcas else ""
    return f"- ({m['diario']}, {m['fecha'][:10]}){extra} {m['titulo']}"


def armar_pedido(prep):
    partes = [f"Sección: {prep['seccion']}. {prep['n_notas']} notas de {prep['n_diarios']} diarios."]
    if prep["nombres"]:
        partes.append("Nombres que más se repiten (en cuántos diarios): "
                      + ", ".join(f"{n} ({c})" for n, c in prep["nombres"]))
    if prep.get("verbos"):
        partes.append("Verbos que repiten varios diarios: " + ", ".join(f"{v} ({c})" for v, c in prep["verbos"]))
    partes.append("\nNOTAS QUE PARECEN CONTAR EL HECHO:")
    partes += [_linea(m) for m in prep["centrales"]]
    bajadas = [m for m in prep["centrales"][:3] if m.get("bajada")]
    if bajadas:
        partes.append("\nBAJADAS DE LAS PRIMERAS:")
        partes += [f"- {m['bajada'][:220]}" for m in bajadas]
    if prep["otras"]:
        partes.append("\nOTRAS NOTAS DEL TEMA (posibles derivados o notas ajenas):")
        partes += [_linea(m) for m in prep["otras"]]
    partes.append("\nDevolvé hecho_central, contexto, derivados y titulo.")
    return "\n".join(partes)


def limpiar_titulo(t):
    """Saca el punto final y los espacios sobrantes (los títulos no llevan punto)."""
    t = " ".join(t.split())
    while t.endswith(".") and not t.endswith("..."):
        t = t[:-1].rstrip()
    return t


def redactar(prep, temperatura=0.2, intentos=2):
    cuerpo = {
        "messages": [
            {"role": "system", "content": SISTEMA},
            {"role": "user", "content": armar_pedido(prep)},
        ],
        "temperature": temperatura,
        "max_tokens": 400,
        "response_format": {"type": "json_schema", "json_schema": {"name": "titulo", "schema": ESQUEMA}},
        "chat_template_kwargs": {"enable_thinking": False},
    }
    datos = json.dumps(cuerpo).encode()
    ultimo_error = None
    for _ in range(intentos):
        t0 = time.time()
        try:
            req = urllib.request.Request(SERVIDOR, data=datos, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=900) as r:
                resp = json.load(r)
            texto = resp["choices"][0]["message"]["content"]
            salida = json.loads(texto)
            salida["titulo"] = limpiar_titulo(salida.get("titulo", ""))
            salida["segundos"] = round(time.time() - t0, 1)
            salida["tokens"] = resp.get("usage", {})
            return salida
        except Exception as e:  # noqa: BLE001 - se registra y se reintenta una vez
            ultimo_error = repr(e)
    return {"error": ultimo_error}
