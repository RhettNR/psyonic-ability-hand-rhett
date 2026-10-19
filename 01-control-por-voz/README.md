# 01 — Control de la mano por voz

Control de la PSYONIC Ability Hand con instrucciones habladas en español. Dices
"cierra la mano" o "apunta con el dedo", y la mano hace el gesto.

```
micrófono ─► faster-whisper ─► LLM ─► capa de seguridad ─► ah_wrapper ─► mano
  (4 s)       (voz a texto)    (texto     (límites, STOP,     (USB-serial)
                               a gesto)    verificación)
```

1. **Voz a texto:** se graban 4 s de audio a 16 kHz y `faster-whisper`
   (modelo `base`, CPU) los transcribe.
2. **Texto a gesto:** un LLM de OpenAI clasifica la intención en uno de los gestos
   permitidos: `MANO_ABIERTA`, `PUNO`, `SENALAR`, `HOME` o `NO_VALIDO`. Si la
   instrucción no es clara, devuelve `NO_VALIDO` y la mano no se mueve.
3. **Seguridad:** cada posición se limita a un rango seguro alrededor de HOME, el
   movimiento se puede cortar con STOP y al final se verifica que la mano llegó
   a la posición pedida.

## Resultados

Medidos con los scripts de [`eval/`](eval/); las tablas completas están en
[`eval/resultados/resumen.md`](eval/resultados/resumen.md).

| Prueba | Resultado |
| --- | --- |
| LLM contra palabras clave (50 instrucciones) | LLM 96.7 % (145/150) contra 54.0 % y 56.0 % de los intérpretes por palabras clave; consistencia del LLM 98 % |
| Voz completa, en silencio (30 ensayos) | 93.3 % de gestos correctos, transcripción exacta 96.7 %, latencia total mediana 1.78 s |
| Voz completa, con ruido (30 ensayos) | 93.3 % de gestos correctos, transcripción exacta 86.7 %, latencia total mediana 1.75 s |
| Precisión de posición (30 movimientos) | 30/30 dentro de ±3 unidades; asentamiento en 0.15 s |
| STOP (5 ensayos) | La mano mantiene la posición: deriva máxima mediana de 0.09 un segundo después |

### Limitaciones conocidas

- "Saluda moviendo la mano" se interpreta como `MANO_ABIERTA`, aunque debería ser
  `NO_VALIDO`. "Dame cinco" se rechaza como `NO_VALIDO`.
- En las pruebas, el STOP llegó cuando el gesto ya iba al 98 %: falta demostrar
  que corta un movimiento a la mitad.
- El LLM necesita internet y una clave de OpenAI.
- El micrófono integrado de la laptop no funcionó; se usó el de unos audífonos.

## Requisitos

- La mano conectada por USB (en la PC de desarrollo: COM3, 460800 baudios).
- Windows con Python 3.10 o superior.
- Un micrófono externo.
- Una clave de la API de OpenAI.

## Instalación

Desde esta carpeta, con el entorno virtual activado (ver el README principal):

```
pip install -r requirements.txt
copy .env.example .env
```

Escribe tu clave en `.env` y cárgala antes de correr los scripts (en CMD):

```
set OPENAI_API_KEY=tu_clave
```

## Uso

1. Busca el número de tu micrófono:
   ```
   py scripts\09_list_microphones.py
   py scripts\10_test_whisper.py
   ```
2. Si no es el 1, cambia `MICROPHONE` al inicio de `scripts\08_voice_control.py`.
3. Corre la interfaz principal:
   ```
   py scripts\08_voice_control.py
   ```
   Presiona **Conectar mano**, luego **Escuchar comando** y di una instrucción en 4 s. También puedes escribirla y usar **Interpretar y ejecutar**. **STOP** detiene
   la mano en cualquier momento.

## Contenido

| Archivo | Qué hace |
| --- | --- |
| `scripts/01_test_connection.py` | Conecta con la mano y lee su posición |
| `scripts/02_move_one_finger.py` | Mueve un solo dedo |
| `scripts/03_calibrate_hand.py` | Calibración manual de posiciones |
| `scripts/04_gestures.py` | Gestos predefinidos |
| `scripts/05_demo_real_hand.py` | Interfaz con botones e intérprete por palabras clave |
| `scripts/06_demo_llm_real_hand.py` | Texto escrito → LLM → gesto |
| `scripts/07_safe_control.py` | Agrega la capa de seguridad (límites, STOP, verificación) |
| `scripts/08_voice_control.py` | **Versión final:** voz → Whisper → LLM → seguridad → mano |
| `scripts/09_list_microphones.py` | Lista los micrófonos disponibles |
| `scripts/10_test_whisper.py` | Prueba la transcripción con Whisper |
| `demo/demo_hackathon.py` | Simulación de la interfaz sin la mano |
| `eval/` | Scripts de evaluación y resultados (ver [`eval/LEEME.md`](eval/LEEME.md)) |

## Créditos

- [PSYONIC `ability_hand`](https://github.com/psyonicinc/ability-hand-api) para el control de la mano.
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) para la transcripción.
- API de OpenAI para la interpretación de instrucciones.
