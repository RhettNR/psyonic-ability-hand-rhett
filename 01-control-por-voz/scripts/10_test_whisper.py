import sounddevice as sd
import numpy as np
from faster_whisper import WhisperModel

MICROPHONE = 1
SAMPLE_RATE = 16000
SECONDS = 4

print("Cargando Whisper...")

model = WhisperModel(
    "base",
    device="cpu",
    compute_type="int8"
)

print("Habla ahora...")

audio = sd.rec(
    int(SECONDS * SAMPLE_RATE),
    samplerate=SAMPLE_RATE,
    channels=1,
    dtype="float32",
    device=MICROPHONE
)

sd.wait()

print("Procesando...")

# Convertir de (N, 1) a (N,)
audio = np.squeeze(audio)

segments, info = model.transcribe(
    audio,
    language="es",
    beam_size=5,
    initial_prompt=(
        "Comandos para una mano robótica PSYONIC. "
        "Ejemplos: abre la mano, cierra la mano, "
        "haz un puño, señala, apunta, regresar a inicio."
    )
)

text = " ".join(
    segment.text
    for segment in segments
).strip()

print("Detectado:")
print(text)