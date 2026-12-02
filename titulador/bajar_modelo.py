"""Baja de Hugging Face el archivo GGUF de un modelo de modelos.json.

Si el repositorio no tiene la cuantización preferida, prueba las siguientes en orden.
Uso: python -m titulador.bajar_modelo ID carpeta  → imprime la ruta del archivo
"""
import json
import sys

from huggingface_hub import hf_hub_download, list_repo_files

PREFERENCIA = ["Q4_K_M", "Q4_K_S", "Q4_0", "IQ4_XS", "Q5_K_M", "Q8_0"]


def elegir(archivos, preferencia):
    ggufs = [a for a in archivos if a.endswith(".gguf") and "mmproj" not in a.lower()]
    for q in preferencia:
        for a in ggufs:
            if q.lower() in a.lower():
                return a
    raise SystemExit(f"No hay un GGUF utilizable. Archivos: {ggufs}")


def main():
    mid, carpeta = sys.argv[1], sys.argv[2]
    with open("modelos.json", encoding="utf-8") as f:
        m = json.load(f)[mid]
    archivo = elegir(list_repo_files(m["repo"]), m.get("preferencia", PREFERENCIA))
    print(f"Bajando {m['repo']}/{archivo}", file=sys.stderr)
    print(hf_hub_download(m["repo"], archivo, local_dir=carpeta))


if __name__ == "__main__":
    main()
