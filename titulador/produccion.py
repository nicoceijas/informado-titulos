"""Titulador en producción (4/12, aprobado por Nico).

Lee el actual.json que publica informado-procesamiento y les pone título a las historias que se ven
en la app (la Semana, sus «afuera» y Hoy). Deja titulos.json, que Informado copia a la app.

Reglas (pedido de Nico del 4/12):
- Un título no se rehace mientras no cambien las notas de la historia. Cada título guarda la
  «huella» de las notas (sha1 de sus ids); si es la misma, se copia sin llamar al modelo, aunque la
  historia haya cambiado de id.
- Si cambian las notas, se vuelve a titular. Mientras tanto queda el título anterior de esa historia.
- Si el control descarta el título (nombres o cifras que no están en las notas, fechas relativas…),
  la app muestra el rótulo automático. El título propuesto queda guardado para comparar.
- Se titula por orden de importancia y con un tope de tiempo: lo que no entra queda pendiente para
  la vuelta siguiente.
- Cada título generado se anota en registro/AAAA-MM-DD.jsonl con el rótulo automático al lado, para
  medir después cómo anduvo.

Uso:
  python -m titulador.produccion ACTUAL.json SALIDA_DIR [--anterior TITULOS.json] [--plan]
                                 [--minutos 100] [--modelo qwen3.5-4b] [--registro registro]
--plan no llama al modelo: cuenta lo pendiente y escribe PENDIENTES=N (para el workflow).
"""
import argparse
import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from titulador.seleccionar import historia_para_titular

AR = timezone(timedelta(hours=-3))
MAX_ANTERIORES = 5


def visibles(actual):
    """Ids de las historias que se ven en la app, en orden de importancia."""
    s, h = actual.get("semana", {}), actual.get("hoy", {})
    orden = []
    for lista in (s.get("propuestos"), h.get("historias"), s.get("propuestos_cuota"), s.get("afuera"), s.get("afuera_cuota")):
        for i in lista or []:
            if i not in orden:
                orden.append(i)
    existentes = {x["id"] for x in actual["historias"]}
    return [i for i in orden if i in existentes]


def huella(hist):
    return hashlib.sha1(",".join(sorted(n["id"] for n in hist["notas"])).encode()).hexdigest()[:12]


def planear(actual, anterior):
    """Devuelve (titulos que siguen valiendo, pendientes en orden, historias preparadas por id)."""
    temas = {t["id"]: t for t in actual["temas"]}
    historias = {h["id"]: historia_para_titular(h, temas) for h in actual["historias"]}
    previos = (anterior or {}).get("titulos", {})
    por_huella = {e["huella"]: e for e in previos.values() if e.get("huella")}
    titulos, pendientes = {}, []
    for hid, hist in historias.items():
        hu = huella(hist)
        if hu in por_huella:              # mismas notas: el mismo título, aunque la historia haya cambiado de id
            titulos[hid] = {**por_huella[hu], "rotulo_actual": hist["titulo_actual"]}
            titulos[hid].pop("desactualizado", None)
        elif hid in previos:              # cambiaron las notas: queda el anterior hasta rehacerlo
            titulos[hid] = {**previos[hid], "rotulo_actual": hist["titulo_actual"], "desactualizado": True}
    for hid in visibles(actual):
        e = titulos.get(hid)
        if not e or e.get("desactualizado"):
            pendientes.append(hid)
    return titulos, pendientes, historias


def titular_una(hist, modelo):
    from titulador.controlar import controlar
    from titulador.preparar import preparar
    from titulador.redactar import redactar

    prep = preparar(hist)
    r = redactar(prep)
    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if "titulo" not in r:
        return None, {"error": r.get("error", "sin respuesta"), "cortar": bool(r.get("cortar"))}
    ok, motivos = controlar(r["titulo"], prep["texto_completo"])
    return {
        "titulo": r["titulo"] if ok else None,
        "propuesto": r["titulo"],
        "hecho_central": r.get("hecho_central", ""),
        "control_ok": ok,
        "control_motivos": motivos,
        "rotulo": hist["titulo_actual"],
        "rotulo_actual": hist["titulo_actual"],
        "huella": huella(hist),
        "n_notas": hist["n_notas"],
        "n_diarios": hist["n_diarios"],
        "seccion": hist["seccion"],
        "generado": ahora,
        "segundos": r.get("segundos"),
        "modelo": modelo,
    }, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("actual")
    ap.add_argument("salida")
    ap.add_argument("--anterior")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--minutos", type=float, default=100)
    ap.add_argument("--modelo", default="qwen3.5-4b")
    ap.add_argument("--registro", default="registro")
    a = ap.parse_args()

    actual = json.loads(Path(a.actual).read_text(encoding="utf-8"))
    anterior = None
    if a.anterior and Path(a.anterior).exists():
        try:
            anterior = json.loads(Path(a.anterior).read_text(encoding="utf-8"))
        except ValueError:
            anterior = None
    titulos, pendientes, historias = planear(actual, anterior)

    if a.plan:
        mismo = bool(anterior) and anterior.get("temas_de") == actual["generado"] and set(anterior.get("titulos", {})) == set(titulos)
        print(f"{len(pendientes)} historias para titular; {len(titulos)} títulos que siguen valiendo.")
        if os.environ.get("GITHUB_ENV"):
            with open(os.environ["GITHUB_ENV"], "a") as f:
                f.write(f"PENDIENTES={len(pendientes)}\nSIN_CAMBIOS={'si' if mismo and not pendientes else 'no'}\n")
        return

    t0, generados, descartados, errores, registro = time.time(), 0, 0, [], []
    for k, hid in enumerate(pendientes):
        if time.time() - t0 > a.minutos * 60:
            break
        hist = historias[hid]
        nuevo, err = titular_una(hist, a.modelo)
        if err:
            errores.append({"id": hid, **err})
            print(f"[{k + 1}/{len(pendientes)}] error · {hist['titulo_actual']} · {err['error'][:120]}", flush=True)
            if err.get("cortar"):  # cupo del día agotado: lo que falta queda pendiente para la vuelta siguiente
                print("Se corta la vuelta: el proveedor no acepta más pedidos por ahora.", flush=True)
                break
            continue
        previo = titulos.get(hid)
        historial = []
        if previo:
            historial = [{c: previo.get(c) for c in ("titulo", "propuesto", "rotulo", "generado", "n_notas")}] + previo.get("anteriores", [])
        nuevo["anteriores"] = historial[:MAX_ANTERIORES]
        titulos[hid] = nuevo
        generados += 1
        descartados += 0 if nuevo["control_ok"] else 1
        registro.append({"id": hid, "temas_de": actual["generado"], **{c: v for c, v in nuevo.items() if c not in ("anteriores", "rotulo_actual")}})
        marca = nuevo["titulo"] or f"DESCARTADO ({'; '.join(nuevo['control_motivos'])}): {nuevo['propuesto']}"
        print(f"[{k + 1}/{len(pendientes)}] {nuevo['segundos']} s · {hist['titulo_actual']} → {marca}", flush=True)

    hechos = {hid for hid in pendientes if hid in titulos and not titulos[hid].get("desactualizado")}
    quedan = [hid for hid in pendientes if hid not in hechos]
    vis = visibles(actual)
    salida = {
        "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "temas_de": actual["generado"],
        "modelo": a.modelo,
        "pendientes": quedan,
        "estadisticas": {
            "visibles": len(vis),
            "visibles_con_titulo": sum(1 for i in vis if titulos.get(i, {}).get("titulo")),
            "generados_esta_vuelta": generados,
            "descartados_esta_vuelta": descartados,
            "errores_esta_vuelta": len(errores),
            "pendientes": len(quedan),
            "segundos_esta_vuelta": round(time.time() - t0),
        },
        "errores": errores[:20],
        "titulos": titulos,
    }
    sal = Path(a.salida)
    sal.mkdir(parents=True, exist_ok=True)
    (sal / "titulos.json").write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if registro:
        reg = Path(a.registro)
        reg.mkdir(parents=True, exist_ok=True)
        dia = datetime.now(AR).date().isoformat()
        with open(reg / f"{dia}.jsonl", "a", encoding="utf-8") as f:
            for r in registro:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps(salida["estadisticas"], ensure_ascii=False))


if __name__ == "__main__":
    main()
