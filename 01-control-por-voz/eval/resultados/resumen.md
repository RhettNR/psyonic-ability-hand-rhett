## Interpretación: LLM frente a palabras clave

| Método | Aciertos | Precisión | Falsos movimientos* | Latencia mediana (s) | p95 (s) |
| --- | --- | --- | --- | --- | --- |
| palabras_clave_05 | 27/50 | 54.0 % | 1/14 | 0.00 | 0.00 |
| palabras_clave_hackathon | 28/50 | 56.0 % | 1/14 | 0.00 | 0.00 |
| llm | 145/150 | 96.7 % | 2/42 | 1.09 | 1.69 |

*Instrucciones inválidas que habrían movido la mano.

### Precisión por categoría

| Método | compuesta | directa | indirecta | invalida | parafrasis | ruido |
| --- | --- | --- | --- | --- | --- | --- |
| palabras_clave_05 | 33.3 % | 75.0 % | 0.0 % | 92.9 % | 26.7 % | 75.0 % |
| palabras_clave_hackathon | 33.3 % | 75.0 % | 0.0 % | 92.9 % | 46.7 % | 25.0 % |
| llm | 100.0 % | 100.0 % | 83.3 % | 95.2 % | 100.0 % | 100.0 % |

Consistencia del LLM (misma etiqueta en todas las repeticiones): 49/50 = 98.0 %

Errores del LLM:

| Instrucción | Esperada | Predicha |
| --- | --- | --- |
| dame cinco | MANO_ABIERTA | NO_VALIDO |
| saluda moviendo la mano | NO_VALIDO | MANO_ABIERTA |

## Mano física: precisión y repetibilidad

| Gesto | N | Dentro de ±3 a 1.2 s | Error máx. mediano 1.2 s | Error máx. mediano 3 s | Asentamiento mediano (s) |
| --- | --- | --- | --- | --- | --- |
| MANO_ABIERTA | 10 | 100.0 % | 1.23 | 1.23 | 0.15 (10/10 se asentaron) |
| PUNO | 10 | 100.0 % | 0.33 | 0.33 | 0.15 (10/10 se asentaron) |
| SENALAR | 10 | 100.0 % | 0.99 | 0.98 | 0.15 (10/10 se asentaron) |

Error mediano por canal a 1.2 s:

| Gesto | indice | medio | anular | menique | pulgar_flex | pulgar_rot |
| --- | --- | --- | --- | --- | --- | --- |
| MANO_ABIERTA | 1.02 | 0.83 | 1.19 | 1.23 | 0.70 | 0.29 |
| PUNO | 0.28 | 0.33 | 0.25 | 0.23 | 0.13 | 0.19 |
| SENALAR | 0.99 | 0.37 | 0.23 | 0.20 | 0.05 | 0.34 |

## STOP

N = 5 | deriva máx. mediana 1 s después del STOP = 0.09 | avance medio del gesto al momento del STOP = 98 %

## Voz: Whisper + LLM

| Condición | Ensayos | Precisión de etiqueta | Transcripción exacta | WER medio | Latencia Whisper mediana (s) | Latencia LLM mediana (s) | Total mediana (s) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ruido | 30 | 93.3 % | 86.7 % | 0.05 | 0.32 | 1.43 | 1.75 |
| silencio | 30 | 93.3 % | 96.7 % | 0.01 | 0.32 | 1.48 | 1.78 |

Origen de los errores de etiqueta:

- ruido: 2 errores; 2 con transcripción imperfecta, 0 con transcripción exacta (error del LLM)
- silencio: 2 errores; 0 con transcripción imperfecta, 2 con transcripción exacta (error del LLM)
