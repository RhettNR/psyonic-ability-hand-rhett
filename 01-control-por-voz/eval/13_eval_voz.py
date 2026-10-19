"""
13 — Evaluación del control por voz: Whisper -> corrección -> LLM.

NO necesita la mano. Necesita micrófono, faster-whisper y OPENAI_API_KEY.
Replica la cadena de 08_voice_control.py (mismo modelo Whisper, mismo
initial_prompt, misma corrección de texto y mismo prompt del LLM).

Para cada frase el script te pide decirla en voz alta, graba 4 s y registra:
  - transcripción de Whisper y texto corregido
  - error de palabras (WER) contra la frase dicha
  - etiqueta del LLM y si es correcta
  - latencia de Whisper, del LLM y total (desde que termina la grabación)

Corre la prueba al menos dos veces con condiciones distintas:
    python 13_eval_voz.py --condicion silencio
    python 13_eval_voz.py --condicion ruido     # música o conversación de fondo

Opciones:
    --microfono 1        índice del micrófono (ver 09_list_microphones.py)
    --repeticiones 2     veces que se dice cada frase
    --modelo-whisper base

Salida: resultados/voz_<condicion>_<fecha>.csv
"""

import argparse
import time
import unicodedata

import numpy as np

from eval_comun import (
    MODEL, PROMPT_VOZ, EscritorCSV, interpretar_llm, ruta_csv,
)

SAMPLE_RATE = 16000
RECORD_SECONDS = 4

FRASES = [
    ("abre la mano", "MANO_ABIERTA"),
    ("extiende todos los dedos", "MANO_ABIERTA"),
    ("estira la mano", "MANO_ABIERTA"),
    ("haz un puño", "PUNO"),
    ("cierra la mano", "PUNO"),
    ("aprieta los dedos", "PUNO"),
    ("señala", "SENALAR"),
    ("apunta con el índice", "SENALAR"),
    ("cierra todos los dedos menos el índice", "SENALAR"),
    ("regresa a la posición inicial", "HOME"),
    ("vuelve al inicio", "HOME"),
    ("levanta el pulgar", "NO_VALIDO"),
    ("toma la botella", "NO_VALIDO"),
    ("¿qué hora es?", "NO_VALIDO"),
    ("saluda con la mano", "NO_VALIDO"),
]


def normalize_whisper_text(text):
    """Copia fiel de 08_voice_control.py."""
    t = text.lower().strip()
    for char in [".", ",", "!", "?", ";", ":"]:
        t = t.replace(char, "")
    corrections = {
        "señarla": "señala", "señalar": "señala", "senala": "señala",
        "senalar": "señala", "apuntar": "apunta", "cerrar": "cierra",
        "sierra": "cierra", "sierra la mano": "cierra la mano",
        "abrir": "abre", "puno": "puño",
    }
    return corrections.get(t, t)


def _palabras(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    for ch in ".,!?¿¡;:":
        s = s.replace(ch, " ")
    return s.split()


def wer(referencia, hipotesis):
    r, h = _palabras(referencia), _palabras(hipotesis)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / max(len(r), 1)


def grabar(sd, microfono):
    """Graba RECORD_SECONDS a 16 kHz. Si el micrófono no acepta 16 kHz,
    graba a su frecuencia nativa y remuestrea a 16 kHz."""
    try:
        audio = sd.rec(int(RECORD_SECONDS * SAMPLE_RATE), samplerate=SAMPLE_RATE,
                       channels=1, dtype="float32", device=microfono)
        sd.wait()
        return np.squeeze(audio)
    except Exception:
        sr = int(sd.query_devices(microfono)["default_samplerate"])
        audio = sd.rec(int(RECORD_SECONDS * sr), samplerate=sr, channels=1,
                       dtype="float32", device=microfono)
        sd.wait()
        audio = np.squeeze(audio)
        t_src = np.arange(len(audio)) / sr
        t_dst = np.arange(int(RECORD_SECONDS * SAMPLE_RATE)) / SAMPLE_RATE
        return np.interp(t_dst, t_src, audio).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--condicion", default="silencio")
    ap.add_argument("--microfono", type=int, default=1)
    ap.add_argument("--repeticiones", type=int, default=2)
    ap.add_argument("--modelo-whisper", default="base")
    ap.add_argument("--modelo", default=MODEL)
    args = ap.parse_args()

    import sounddevice as sd
    from faster_whisper import WhisperModel

    print("Cargando Whisper...")
    t0 = time.perf_counter()
    whisper = WhisperModel(args.modelo_whisper, device="cpu", compute_type="int8")
    print(f"Whisper cargado en {time.perf_counter() - t0:.1f} s\n")

    out = EscritorCSV(ruta_csv(f"voz_{args.condicion}"), [
        "condicion", "frase", "esperada", "repeticion", "whisper_crudo",
        "texto_corregido", "wer", "transcripcion_exacta", "predicha", "correcta",
        "latencia_whisper_s", "latencia_llm_s", "latencia_total_s", "salida_llm"])

    ok_total = n_total = 0
    try:
        for frase, esperada in FRASES:
            for rep in range(1, args.repeticiones + 1):
                input(f"\nDi: «{frase}»  ({rep}/{args.repeticiones}) — Enter y habla...")
                audio = grabar(sd, args.microfono)

                t_fin_grab = time.perf_counter()
                segments, _ = whisper.transcribe(
                    np.squeeze(audio).astype(np.float32), language="es", beam_size=5,
                    vad_filter=True,
                    initial_prompt=("Comandos para una mano robótica PSYONIC. "
                                    "Ejemplos: abre la mano, cierra la mano, "
                                    "haz un puño, señala, apunta, "
                                    "regresa a la posición inicial."))
                crudo = " ".join(s.text for s in segments).strip()
                t_whisper = time.perf_counter() - t_fin_grab

                corregido = normalize_whisper_text(crudo)
                try:
                    pred, raw, t_llm = interpretar_llm(corregido, prompt=PROMPT_VOZ,
                                                       model=args.modelo)
                except Exception as exc:
                    pred, raw, t_llm = "ERROR", str(exc), 0.0
                t_total = time.perf_counter() - t_fin_grab

                w = wer(frase, crudo)
                ok = int(pred == esperada)
                ok_total += ok
                n_total += 1
                out.fila(condicion=args.condicion, frase=frase, esperada=esperada,
                         repeticion=rep, whisper_crudo=crudo, texto_corregido=corregido,
                         wer=f"{w:.3f}", transcripcion_exacta=int(w == 0),
                         predicha=pred, correcta=ok,
                         latencia_whisper_s=f"{t_whisper:.3f}",
                         latencia_llm_s=f"{t_llm:.3f}",
                         latencia_total_s=f"{t_total:.3f}",
                         salida_llm=raw.replace("\n", " | "))
                print(f"  Whisper: {crudo!r} | WER {w:.2f} | LLM: {pred} "
                      f"({'OK' if ok else 'FALLO'}) | total {t_total:.2f} s")
    except KeyboardInterrupt:
        print("\nInterrumpido.")
    finally:
        out.cerrar()
        if n_total:
            print(f"\nAciertos: {ok_total}/{n_total} = {100 * ok_total / n_total:.1f} %")
        print(f"CSV guardado en: {out.ruta}")


if __name__ == "__main__":
    main()
