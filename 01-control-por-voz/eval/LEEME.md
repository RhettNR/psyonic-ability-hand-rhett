# Pruebas de evaluación — Sprints 2 y 3

Corre estos scripts desde esta carpeta (`eval/`) con el mismo entorno de
Python que los scripts 01–10. No dependen de ellos: `eval_comun.py` trae
copias fieles de los intérpretes y prompts que evalúan. Los resultados se
guardan en `eval/resultados/`.

| Script | Necesita | Duración aprox. | Qué mide |
| --- | --- | --- | --- |
| `11_eval_llm_vs_palabras_clave.py` | OPENAI_API_KEY (sin mano) | 3–5 min | Precisión del LLM contra palabras clave en 50 instrucciones, consistencia y latencia |
| `12_eval_posicion_mano.py` | La mano en COM3 (sin LLM) | ~10 min | Error de posición, repetibilidad, asentamiento, STOP y límites |
| `13_eval_voz.py` | Micrófono + OPENAI_API_KEY (sin mano) | ~6 min por condición | Whisper + LLM: precisión, WER y latencias |
| `14_resumen_resultados.py` | Nada | segundos | Junta todos los CSV en tablas (`resultados/resumen.md`) |

## Orden sugerido

```
python 11_eval_llm_vs_palabras_clave.py
python 12_eval_posicion_mano.py
python 13_eval_voz.py --condicion silencio
python 13_eval_voz.py --condicion ruido        # con música o plática de fondo
python 14_resumen_resultados.py
```


## Notas

- `12` solo usa los 3 gestos ya probados y los límites seguros de `07`.
  Ctrl+C regresa la mano a HOME y cierra la conexión.
- En `13`, el micrófono por defecto es el 1 (micrófono de los audífonos; el de la laptop no funcionó). Si cambia:
  `python ../scripts/09_list_microphones.py` y luego `--microfono N`.
- Si el modelo del LLM cambia, pasa `--modelo <nombre>` a 11 y 13.
- Si `11` marca errores de API en algunas filas, vuelve a correrlo;
  el resumen usa todos los CSV de la carpeta.
