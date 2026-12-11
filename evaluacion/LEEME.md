# Evaluación del titulador

Pedido de Nico (10/12/2026): probar modelos e instrucciones del titulador sin mirar títulos a mano.

- `conjunto.json`: 150 historias congeladas de 14 días (27/11 al 10/12), repartidas entre las seis secciones. 25 son historias que evolucionan (prueban la vigencia), 15 juntan temas distintos, 5 son de servicio y 3 no tienen un hecho claro.
- `fichas.jsonl`: una ficha por historia, escrita por Claude. `h` es el hecho vigente; `d`, los datos que no pueden faltar (cada grupo necesita al menos una coincidencia, sin tildes ni mayúsculas); `n`, lo que el título no puede decir (un hecho vencido, otra historia mezclada); `t`, el tipo de historia.
- `variantes/`: instrucciones alternativas para probar. Vacío = las de producción.
- `resultados/`: lo que deja cada evaluación.

**Objetivo (Nico, 10/12):** al menos 90 % de títulos que cumplen su ficha, ningún dato inventado y menos de 5 % de descartes del control.

**Cómo se usa:** workflow «Evaluar el titulador», a mano (pestaña Actions). Evalúa el código de la rama desde la que se lanza: `main` para medir producción, o una rama corta para probar un cambio antes de unirlo (regla de `CLAUDE.md` de `informado`). Primero en Google (no gasta el cupo de Cloudflare); la variante ganadora se confirma una vez en Cloudflare antes de pasar a producción.

**Límite conocido:** la ficha compara palabras. Un título correcto dicho con otras palabras puede no cumplir; esos casos se revisan y se corrige la ficha, nunca el resultado.
