"""Arma la entrada de la prueba a partir de datos/temas/actual.json de Informado.

Toma las historias (lo que la app muestra como tema) de la propuesta de la semana
y las de hoy con al menos 5 notas, y guarda de cada nota solo lo que Informado ya
guarda: diario, título, bajada breve, fecha y si estuvo en la tapa.

Uso: python -m titulador.seleccionar [ruta_o_url_actual.json] salida.json [--max 30]
"""
import argparse
import json
import urllib.request

URL_ACTUAL = "https://raw.githubusercontent.com/nicoceijas/informado/main/datos/temas/actual.json"


def cargar(origen):
    if origen.startswith("http"):
        with urllib.request.urlopen(origen, timeout=60) as r:
            return json.load(r)
    with open(origen, encoding="utf-8") as f:
        return json.load(f)


def es_tapa(n):
    pos = n.get("home_mejor_pos")
    return bool(n.get("edicion_impresa")) or (pos is not None and pos <= 3)


def historia_para_titular(h, temas):
    """Una historia de actual.json con sus notas (solo lo que Informado ya guarda), ordenadas por fecha."""
    notas, vistas = [], set()
    for tid in h["temas"]:
        for n in temas.get(tid, {}).get("notas", []):
            if n["id"] in vistas:
                continue
            vistas.add(n["id"])
            notas.append({
                "id": n["id"],
                "diario": n["diario"],
                "titulo": n["titulo"],
                "bajada": (n.get("bajada") or "")[:300],
                "fecha": n["fecha"],
                "tapa": es_tapa(n),
            })
    notas.sort(key=lambda n: n["fecha"])
    return {
        "id": h["id"],
        "seccion": h["seccion"],
        "titulo_actual": h["titulo"],
        "ultimo": h["ultimo"],
        "n_notas": len(notas),
        "n_diarios": len({n["diario"] for n in notas}),
        "notas": notas,
    }


def armar(actual, maximo=30, min_notas=5):
    historias = {h["id"]: h for h in actual["historias"]}

    elegidas = list(actual["semana"]["propuestos"])
    resto = [historias[i] for i in actual["hoy"]["temas"] if i in historias and i not in elegidas]
    resto = [h for h in resto if h["n_notas"] >= min_notas]
    resto.sort(key=lambda h: -h["puntaje"])
    elegidas += [h["id"] for h in resto]
    elegidas = elegidas[:maximo]

    temas = {t["id"]: t for t in actual["temas"]}
    salida = [historia_para_titular(historias[hid], temas) for hid in elegidas]
    return {"generado": actual["generado"], "historias": salida}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("origen", nargs="?", default=URL_ACTUAL)
    ap.add_argument("salida")
    ap.add_argument("--max", type=int, default=30)
    a = ap.parse_args()
    datos = armar(cargar(a.origen), a.max)
    with open(a.salida, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    print(f"{len(datos['historias'])} historias → {a.salida}")


if __name__ == "__main__":
    main()
