"""Corre las tres capas sobre una entrada y guarda los resultados de un modelo.

Uso: python -m titulador.correr entrada.json salida.json --modelo NOMBRE
     (con un llama-server escuchando en 127.0.0.1:8080)
     python -m titulador.correr entrada.json salida.json --solo-preparar
"""
import argparse
import json
import time

from titulador.controlar import controlar
from titulador.preparar import preparar
from titulador.redactar import armar_pedido, redactar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada")
    ap.add_argument("salida")
    ap.add_argument("--modelo", default="")
    ap.add_argument("--solo-preparar", action="store_true", help="muestra lo que recibiría el modelo, sin llamarlo")
    a = ap.parse_args()

    with open(a.entrada, encoding="utf-8") as f:
        entrada = json.load(f)

    resultados, t0 = [], time.time()
    for i, h in enumerate(entrada["historias"], 1):
        prep = preparar(h)
        fila = {"id": h["id"], "seccion": h["seccion"], "titulo_actual": h["titulo_actual"],
                "n_notas": h["n_notas"], "n_diarios": h["n_diarios"]}
        if a.solo_preparar:
            fila["pedido"] = armar_pedido(prep)
        else:
            r = redactar(prep)
            fila.update(r)
            if "titulo" in r:
                ok, motivos = controlar(r["titulo"], prep["texto_completo"])
                fila["control_ok"], fila["control_motivos"] = ok, motivos
                fila["titulo_final"] = r["titulo"] if ok else h["titulo_actual"]
            print(f"[{i}/{len(entrada['historias'])}] {r.get('segundos', '?')} s · {h['titulo_actual']} → {r.get('titulo', r.get('error'))}", flush=True)
        resultados.append(fila)

    with open(a.salida, "w", encoding="utf-8") as f:
        json.dump({"modelo": a.modelo, "entrada": a.entrada, "segundos_total": round(time.time() - t0),
                   "resultados": resultados}, f, ensure_ascii=False, indent=1)
    print(f"Listo: {a.salida} ({round(time.time() - t0)} s)")


if __name__ == "__main__":
    main()
