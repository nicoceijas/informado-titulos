# informado-titulos

Titulador de temas para [Informado](https://github.com/nicoceijas/informado). Lee los temas que arma Informado y propone un título que diga el hecho central, en lugar de los rótulos de tres palabras («Warren Buffett, imperio y fortuna» → «Murió Warren Buffett a los 96 años»).

Es un proyecto aparte: no toca Informado. Por ahora es una **prueba** para comparar títulos.

## Cómo funciona

Tres capas, todo gratis y dentro de GitHub Actions:

1. **Preparar** (`titulador/preparar.py`, con spaCy): marca en cada titular los nombres propios y si cuenta un hecho o es un derivado («Cómo…», «Las seis lecciones…»). Cuenta en cuántos diarios aparece cada nombre y cada verbo, marca las primeras notas del tema y las de tapa. Son pistas, no decisiones.
2. **Decidir y titular** (`titulador/redactar.py`): un modelo de lenguaje chico corre en la máquina de GitHub con [llama.cpp](https://github.com/ggml-org/llama.cpp). Responde en este orden: hecho central → contexto → derivados → título.
3. **Controlar** (`titulador/controlar.py`): si el título trae un nombre o una cifra que no está en las notas, se descarta y queda el nombre actual.

## La prueba

- `entrada/semana-2026-12-02.json`: 24 temas congelados del 2/12/2026 (los 12 de la semana y los de hoy con 5 notas o más). De cada nota, solo lo que Informado ya guarda: diario, título, bajada breve, fecha y tapa.
- `referencia/semana-2026-12-02.json`: títulos escritos a mano como patrón.
- `modelos.json`: los modelos que se prueban (se bajan de Hugging Face en cada corrida y quedan en caché).
- Se dispara a mano: **Actions › Prueba de títulos › Run workflow**. Cada modelo corre en paralelo y al final se guarda `resultados/comparacion.md` (para leer) y `resultados/comparacion.csv`.

Para ver qué recibe el modelo sin correrlo:

```
pip install -r requirements.txt && python -m spacy download es_core_news_md
python -m titulador.correr entrada/semana-2026-12-02.json salida.json --solo-preparar
```

Resultados por ronda en `resultados/ronda1/` (Qwen 3.5, Gemma 4 y Qwen 3) y `resultados/ronda2/` (Qwen 3.5 y Gemma 4, sin fechas relativas ni punto final).
