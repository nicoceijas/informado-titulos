"""Capa 2: el modelo decide el hecho central y titula.

Le habla al modelo por la API compatible con OpenAI, en uno de dos lugares:
- local: un llama-server (llama.cpp) en la misma máquina, con Qwen 3.5 4B;
- cloudflare (10/12, pedido de Nico): Workers AI, si el workflow pone PROVEEDOR=cloudflare
  y pasa CF_CUENTA, CF_CLAVE y CF_MODELO.
- google (10/12, solo para la evaluación del repositorio informado-evaluacion): el mismo Gemma 4 en Google AI Studio, si el workflow
  pone PROVEEDOR=google y pasa GEMINI_API_KEY (y opcionalmente GEMINI_MODELO).
La respuesta es un JSON con cuatro campos, en este orden, para que el modelo primero
discrimine y recién después titule:
  hecho_central → contexto → derivados → titulo
En local el formato está forzado por el servidor; en Cloudflare se pide en el texto y se
revisa al leerlo (si no es un JSON válido, se reintenta una vez).
"""
import json
import os
import time
import urllib.error
import urllib.request

SERVIDOR = "http://127.0.0.1:8080/v1/chat/completions"
MODELO_CF = "@cf/google/gemma-4-26b-a4b-it"
URL_CF = "https://api.cloudflare.com/client/v4/accounts/{cuenta}/ai/v1/chat/completions"
URL_GOOGLE = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
MODELO_GOOGLE = "gemma-4-26b-a4b-it"
# 15/12 (rama corta «eficiencia-titulos», pedido de Nico): la app usa solo el título y se guarda el hecho
# central; el contexto y los derivados no se usan y la salida cuesta 3 veces más por token que la entrada.
FORMATO = ('Respondé con un solo objeto JSON, sin texto antes ni después, con esta forma exacta: '
           '{"hecho_central": "...", "titulo": "..."}')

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

# Instrucciones «vigencia» (11/12, aprobadas por Nico tras la evaluación: 98 % frente a 95 % de las anteriores).
SISTEMA = """Sos editor de un agrupador de noticias argentino. Recibís las notas de varios diarios que el sistema juntó en un mismo tema y tenés que ponerle un título al tema. El título tiene que contar lo que el lector necesita saber hoy.

Criterio:
1. Primero identificá el HECHO VIGENTE: el hecho más nuevo del tema que sigue importando. Las notas traen fecha: mirá las más recientes. Si las primeras notas anticipaban algo (una sesión, una votación, un partido, un fallo, un anuncio, una asunción) y las más nuevas cuentan lo que pasó, el hecho vigente es lo que pasó. Si las más nuevas cuentan un desenlace que cambia la historia (una condena, una multa, una sanción, una renuncia, una asunción, una suspensión), ese desenlace es el hecho vigente. Las marcas «primeras notas» y las bajadas de las primeras sirven de contexto: no indican cuál es el hecho vigente.
2. Separá el CONTEXTO que precisa el hecho (lugar, instancia, cifra clave, fecha) de los DERIVADOS: notas que siguen hablando del tema sin ser el hecho (perfiles, listas, consejos, frases sueltas, cómo ver, curiosidades). Los derivados no van en el título.
3. Si alguna nota no tiene nada que ver con el resto, ignorala. Si el tema junta dos historias distintas, titulá la que cuentan más notas y más diarios.
4. El título dice el hecho vigente en una oración corta, con verbo, de 5 a 14 palabras. Puede sumar un dato de contexto. Ejemplos de forma: «Murió X a los 90 años», «El Senado aprobó la ley Y», «Rosario declaró la emergencia hídrica por la bajante del Paraná».
5. Usá solo nombres, cifras y lugares que aparezcan en las notas. No inventes ni opines. Nada de preguntas, signos de exclamación ni frases de enganche.
6. Si el tema tiene varios hechos encadenados, titulá el más nuevo que cuenten al menos dos diarios. Nunca titules un anuncio o una previa si las notas más nuevas ya cuentan el resultado.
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
    partes.append("\nDevolvé hecho_central y titulo.")
    return "\n".join(partes)


def limpiar_titulo(t):
    """Saca el punto final y los espacios sobrantes (los títulos no llevan punto)."""
    t = " ".join(t.split())
    while t.endswith(".") and not t.endswith("..."):
        t = t[:-1].rstrip()
    return t


def destino(entorno=None):
    """Adónde se manda el pedido: (url, encabezados, nombre del modelo o None si es el local)."""
    entorno = os.environ if entorno is None else entorno
    encabezados = {"Content-Type": "application/json"}
    if entorno.get("PROVEEDOR") == "cloudflare":
        encabezados["Authorization"] = f"Bearer {entorno['CF_CLAVE']}"
        return URL_CF.format(cuenta=entorno["CF_CUENTA"]), encabezados, entorno.get("CF_MODELO") or MODELO_CF
    if entorno.get("PROVEEDOR") == "google":
        encabezados["Authorization"] = f"Bearer {entorno['GEMINI_API_KEY']}"
        return URL_GOOGLE, encabezados, entorno.get("GEMINI_MODELO") or MODELO_GOOGLE
    return SERVIDOR, encabezados, None


def armar_cuerpo(prep, temperatura, modelo, sistema=None, unir_sistema=False):
    """sistema: instrucciones alternativas (evaluación); unir_sistema: mandarlas dentro del mensaje del usuario."""
    pedido = armar_pedido(prep)
    sistema = sistema or SISTEMA
    if modelo is None:  # local: el servidor fuerza el formato (sin cambios desde el 4/12)
        return {
            "messages": [
                {"role": "system", "content": sistema},
                {"role": "user", "content": pedido},
            ],
            "temperature": temperatura,
            "max_tokens": 400,
            "response_format": {"type": "json_schema", "json_schema": {"name": "titulo", "schema": ESQUEMA}},
            "chat_template_kwargs": {"enable_thinking": False},
        }
    return {  # Cloudflare o Google: el formato se pide en el texto
        "model": modelo,
        "messages": ([{"role": "user", "content": f"{sistema}\n\n{pedido}\n\n{FORMATO}"}] if unir_sistema else
                     [{"role": "system", "content": sistema}, {"role": "user", "content": f"{pedido}\n\n{FORMATO}"}]),
        "temperature": temperatura,
        # Gemma 4 razona antes de responder: sin esto, gastaba todo el límite pensando y la respuesta
        # llegaba vacía (10/12). Se apaga el razonamiento y se da margen por si igual razona.
        "chat_template_kwargs": {"enable_thinking": False},
        "max_completion_tokens": 1500,
    }


def extraer_json(texto):
    """Lee el objeto JSON de la respuesta aunque venga entre ``` o con texto alrededor."""
    t = (texto or "").strip()
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j < i:
        raise ValueError(f"la respuesta no trae un JSON: {t[:120]!r}")
    salida = json.loads(t[i:j + 1])
    if not isinstance(salida, dict) or not isinstance(salida.get("titulo"), str):
        raise ValueError("el JSON no trae «titulo»")
    return salida


_UNIR_SISTEMA = False  # se prende solo si Google rechaza las instrucciones de sistema


def redactar(prep, temperatura=0.2, intentos=2, sistema=None):
    global _UNIR_SISTEMA
    url, encabezados, modelo = destino()
    google = os.environ.get("PROVEEDOR") == "google"
    def cuerpo_para(unir):
        c = armar_cuerpo(prep, temperatura, modelo, sistema, unir)
        if google:  # la API de Google usa los nombres estándar y no acepta los de la plantilla
            c.pop("chat_template_kwargs", None)
            c["max_tokens"] = c.pop("max_completion_tokens", 1500)
        return c

    datos = json.dumps(cuerpo_para(_UNIR_SISTEMA)).encode()
    ultimo_error = None
    for intento in range(intentos + (3 if google else 0)):
        t0 = time.time()
        try:
            req = urllib.request.Request(url, data=datos, headers=encabezados)
            with urllib.request.urlopen(req, timeout=900) as r:
                resp = json.load(r)
            eleccion = resp["choices"][0]
            mensaje = eleccion.get("message") or {}
            texto = mensaje.get("content") or ""
            if not texto.strip():
                raise ValueError(f"respuesta vacía · fin: {eleccion.get('finish_reason')} · "
                                 f"uso: {resp.get('usage')} · campos: {sorted(mensaje)}")
            salida = extraer_json(texto)
            salida["titulo"] = limpiar_titulo(salida.get("titulo", ""))
            salida["segundos"] = round(time.time() - t0, 1)
            salida["tokens"] = resp.get("usage", {})
            return salida
        except urllib.error.HTTPError as e:
            cuerpo = e.read().decode(errors="replace")[:300]
            # 429: se terminó el cupo del día o hay demasiados pedidos. No tiene sentido seguir en esta vuelta.
            if e.code == 429 and google:  # el plan gratis de Google limita pedidos por minuto: se espera y se reintenta
                time.sleep(20 * (intento + 1))
                ultimo_error = f"HTTP 429: {cuerpo}"
                continue
            if e.code == 429:
                return {"error": f"HTTP 429: {cuerpo}", "cortar": True}
            if e.code == 400 and google and not _UNIR_SISTEMA and "instruction" in cuerpo.lower():
                _UNIR_SISTEMA = True
                datos = json.dumps(cuerpo_para(True)).encode()
                continue
            if e.code >= 500 and google:
                time.sleep(5)
            ultimo_error = f"HTTP {e.code}: {cuerpo}"
        except Exception as e:  # noqa: BLE001 - se registra y se reintenta una vez
            ultimo_error = repr(e)
    return {"error": ultimo_error}
