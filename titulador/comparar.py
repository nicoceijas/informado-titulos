"""Junta el nombre actual, el de cada modelo y el de referencia en una tabla.

Uso: python -m titulador.comparar entrada.json carpeta_resultados
Escribe comparacion.md y comparacion.csv en la carpeta de resultados.
"""
import csv
import glob
import json
import os
import sys


def main():
    entrada_path, carpeta = sys.argv[1], sys.argv[2]
    with open(entrada_path, encoding="utf-8") as f:
        entrada = json.load(f)
    ref_path = os.path.join("referencia", os.path.basename(entrada_path))
    referencia = {}
    if os.path.exists(ref_path):
        with open(ref_path, encoding="utf-8") as f:
            referencia = {r["id"]: r for r in json.load(f)["titulos"]}

    with open("modelos.json", encoding="utf-8") as f:
        nombres = {k: v["nombre"] for k, v in json.load(f).items()}

    modelos = {}
    for p in sorted(glob.glob(os.path.join(carpeta, "*.json"))):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        if "resultados" in d and d.get("modelo"):
            modelos[d["modelo"]] = {"total": d.get("segundos_total"),
                                    "filas": {r["id"]: r for r in d["resultados"]}}

    md = [f"# Prueba de títulos · {os.path.basename(entrada_path)}", ""]
    for m, d in modelos.items():
        filas = d["filas"].values()
        ok = sum(1 for r in filas if r.get("control_ok"))
        seg = [r["segundos"] for r in filas if "segundos" in r]
        prom = round(sum(seg) / len(seg), 1) if seg else "?"
        md.append(f"- **{nombres.get(m, m)}:** {ok}/{len(d['filas'])} pasaron el control · {prom} s por tema · {d['total']} s en total")
    md.append("")

    encabezado = ["id", "seccion", "notas", "actual"] + [nombres.get(m, m) for m in modelos] + ["referencia"]
    tabla = []
    for h in entrada["historias"]:
        md.append(f"## {h['titulo_actual']}")
        md.append(f"*{h['seccion']} · {h['n_notas']} notas de {h['n_diarios']} diarios*")
        md.append("")
        fila = [h["id"], h["seccion"], h["n_notas"], h["titulo_actual"]]
        for m, d in modelos.items():
            r = d["filas"].get(h["id"], {})
            t = r.get("titulo") or f"(error: {r.get('error', 'sin datos')})"
            marca = "" if r.get("control_ok", True) else f" ⚠ descartado: {'; '.join(r.get('control_motivos', []))}"
            md.append(f"- **{nombres.get(m, m)}:** {t}{marca}")
            if r.get("hecho_central"):
                md.append(f"  - hecho central: {r['hecho_central']}")
            fila.append(t + marca)
        ref = referencia.get(h["id"], {})
        if ref:
            md.append(f"- **Referencia:** {ref['titulo']}")
            if ref.get("hecho_central"):
                md.append(f"  - hecho central: {ref['hecho_central']}")
        fila.append(ref.get("titulo", ""))
        md.append("")
        tabla.append(fila)

    with open(os.path.join(carpeta, "comparacion.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    with open(os.path.join(carpeta, "comparacion.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(encabezado)
        w.writerows(tabla)
    print(f"{len(tabla)} temas, {len(modelos)} modelos → {carpeta}/comparacion.md")


if __name__ == "__main__":
    main()
