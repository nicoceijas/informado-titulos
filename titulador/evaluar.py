"""Evaluación del titulador contra el conjunto de prueba (10/12, pedido de Nico).

Titula cada historia del conjunto con el mismo código de producción (pistas, redacción y control) y
compara el título con la ficha de la historia: el hecho vigente, los datos que no pueden faltar y lo
que no puede decir. Así se prueban modelos e instrucciones sin mirar títulos a mano.

Objetivo fijado por Nico (10/12): al menos 90 % de títulos que cumplen su ficha, ningún dato inventado
y menos de 5 % de títulos descartados por el control.

Uso:
  python -m titulador.evaluar [--limite N] [--casos c001,c002] [--instrucciones ARCHIVO]
                              [--nombre base] [--salida evaluacion/resultados]
Dónde corre el modelo sale de PROVEEDOR (google, cloudflare o local), igual que en producción.
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from titulador.ficha import cumple

OBJETIVO = {"cumplen": 0.90, "inventados": 0, "descartados": 0.05}


def inventado(motivos):
    return any("no está en las notas" in m for m in motivos)


def evaluar_caso(hist, ficha, sistema=None):
    from titulador.controlar import controlar
    from titulador.preparar import preparar
    from titulador.redactar import redactar

    prep = preparar(hist)
    r = redactar(prep, sistema=sistema)
    fila = {"caso": hist["caso"], "tipo": ficha["t"], "hecho": ficha["h"]}
    if "titulo" not in r:
        return {**fila, "error": r.get("error", "sin respuesta")}
    ok_control, motivos_control = controlar(r["titulo"], prep["texto_completo"])
    ok_ficha, motivos_ficha = cumple(r["titulo"], ficha)
    return {**fila, "titulo": r["titulo"], "hecho_modelo": r.get("hecho_central", ""),
            "cumple": ok_ficha and ok_control, "cumple_ficha": ok_ficha, "motivos_ficha": motivos_ficha,
            "control_ok": ok_control, "motivos_control": motivos_control,
            "inventado": inventado(motivos_control), "segundos": r.get("segundos"), "tokens": r.get("tokens", {})}


def resumir(filas):
    hechas = [f for f in filas if "error" not in f]
    n = len(hechas) or 1
    res = {
        "historias": len(filas),
        "tituladas": len(hechas),
        "errores": len(filas) - len(hechas),
        "cumplen": round(sum(f["cumple"] for f in hechas) / n, 3),
        "cumplen_ficha": round(sum(f["cumple_ficha"] for f in hechas) / n, 3),
        "descartados": round(sum(not f["control_ok"] for f in hechas) / n, 3),
        "inventados": sum(f["inventado"] for f in hechas),
    }
    por_tipo = {}
    for f in hechas:
        t = por_tipo.setdefault(f["tipo"], [0, 0])
        t[0] += f["cumple"]
        t[1] += 1
    res["por_tipo"] = {k: f"{v[0]}/{v[1]}" for k, v in sorted(por_tipo.items())}
    res["alcanza_objetivo"] = (res["cumplen"] >= OBJETIVO["cumplen"] and res["inventados"] <= OBJETIVO["inventados"]
                               and res["descartados"] < OBJETIVO["descartados"] and res["errores"] == 0)
    return res


def informe(nombre, proveedor, res, filas):
    lineas = [f"## Evaluación del titulador · {nombre} · {proveedor}", "",
              f"- Historias: {res['tituladas']} de {res['historias']} (errores: {res['errores']})",
              f"- **Cumplen su ficha: {res['cumplen']:.0%}** (objetivo: 90 %)",
              f"- Inventados: {res['inventados']} (objetivo: 0)",
              f"- Descartados por el control: {res['descartados']:.0%} (objetivo: menos de 5 %)",
              f"- Por tipo: {res['por_tipo']}",
              f"- ¿Alcanza el objetivo? **{'sí' if res['alcanza_objetivo'] else 'no'}**", "", "### No cumplen", ""]
    for f in filas:
        if "error" in f:
            lineas.append(f"- {f['caso']} · error: {f['error'][:150]}")
        elif not f["cumple"]:
            lineas.append(f"- {f['caso']} · «{f['titulo']}» · {'; '.join(f['motivos_ficha'] + f['motivos_control'])}")
    return "\n".join(lineas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--conjunto", default="evaluacion/conjunto.json")
    ap.add_argument("--fichas", default="evaluacion/fichas.jsonl")
    ap.add_argument("--limite", type=int, default=0)
    ap.add_argument("--casos", default="")
    ap.add_argument("--instrucciones", default="")
    ap.add_argument("--nombre", default="base")
    ap.add_argument("--salida", default="evaluacion/resultados")
    ap.add_argument("--pausa", type=float, default=None, help="segundos entre pedidos (Google limita por minuto)")
    a = ap.parse_args()

    conjunto = json.loads(Path(a.conjunto).read_text(encoding="utf-8"))
    fichas = {f["c"]: f for f in map(json.loads, Path(a.fichas).read_text(encoding="utf-8").splitlines()) if f}
    if a.casos:
        quiero = {c.strip() for c in a.casos.split(",") if c.strip()}
        conjunto = [h for h in conjunto if h["caso"] in quiero]
    if a.limite:
        conjunto = conjunto[:a.limite]
    sistema = Path(a.instrucciones).read_text(encoding="utf-8").strip() if a.instrucciones else None
    proveedor = os.environ.get("PROVEEDOR", "local")
    pausa = a.pausa if a.pausa is not None else (4.0 if proveedor == "google" else 0.0)

    filas = []
    for k, hist in enumerate(conjunto):
        fila = evaluar_caso(hist, fichas[hist["caso"]], sistema)
        filas.append(fila)
        marca = fila.get("error") or ("✓" if fila["cumple"] else "✗") + f" {fila['titulo']}"
        print(f"[{k + 1}/{len(conjunto)}] {hist['caso']} {marca}"[:220], flush=True)
        if pausa:
            time.sleep(pausa)

    res = resumir(filas)
    ahora = datetime.now(timezone.utc)
    salida = {"generado": ahora.isoformat(timespec="seconds"), "nombre": a.nombre, "proveedor": proveedor,
              "modelo": os.environ.get("CF_MODELO") if proveedor == "cloudflare" else os.environ.get("GEMINI_MODELO"),
              "instrucciones": a.instrucciones or "producción", "rama": os.environ.get("TITULADOR_REF", ""),
              "resumen": res, "filas": filas}
    dir_salida = Path(a.salida)
    dir_salida.mkdir(parents=True, exist_ok=True)
    archivo = dir_salida / f"{ahora:%Y-%m-%d-%H%M}-{proveedor}-{a.nombre}.json"
    archivo.write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    texto = informe(a.nombre, proveedor, res, filas)
    print(texto)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(texto + "\n")
    print(f"Resultado guardado en {archivo}")


if __name__ == "__main__":
    main()
