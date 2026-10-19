import os
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

from ah_wrapper import AHSerialClient
from openai import OpenAI


# ============================================================
# CONFIGURACIÓN
# ============================================================

MODEL = "gpt-5.6-luna"

# Micrófono detectado en tu PC:
# 1 = Microphone Array (Intel Smart Sound), MME
MICROPHONE = 1

SAMPLE_RATE = 16000
RECORD_SECONDS = 4

WHISPER_MODEL_SIZE = "base"

HAND_CLIENT = None
HOME = None

STOP_EVENT = threading.Event()
SERIAL_LOCK = threading.Lock()
MOTION_THREAD = None

WHISPER_MODEL = None


# ============================================================
# GESTOS
# ============================================================

GESTURE_OFFSETS = {
    "MANO_ABIERTA": [-20, -20, -20, -20, -15, +10],
    "PUNO":         [+25, +25, +25, +25, +18, -12],
    "SENALAR":      [-15, +25, +25, +25, +12,  -8],
}

SECRET_GESTURES = {
    "fuk u": [+25, -15, +25, +25, +15, -10],
    "spider": [-15, +25, +25, -15, +15, -10],
}

VALID_GESTURES = set(GESTURE_OFFSETS) | {
    "HOME",
    "NO_VALIDO"
}


# ============================================================
# SEGURIDAD
# ============================================================

SAFE_OFFSET_LIMITS = [
    (-25.0, +30.0),
    (-25.0, +30.0),
    (-25.0, +30.0),
    (-25.0, +30.0),
    (-20.0, +25.0),
    (-20.0, +15.0),
]

POSITION_TOLERANCE = 3.0
SETTLE_TIME = 1.2


# ============================================================
# UTILIDADES DE INTERFAZ
# ============================================================

def ui_set(var, value):
    root.after(0, lambda: var.set(value))


def ui_error(title, message):
    root.after(
        0,
        lambda: messagebox.showerror(title, message)
    )


def ui_warning(title, message):
    root.after(
        0,
        lambda: messagebox.showwarning(title, message)
    )


# ============================================================
# WHISPER
# ============================================================

def load_whisper():
    global WHISPER_MODEL

    if WHISPER_MODEL is not None:
        return

    ui_set(voice_var, "Cargando Whisper...")
    ui_set(status_var, "Cargando modelo de voz...")

    try:
        WHISPER_MODEL = WhisperModel(
            WHISPER_MODEL_SIZE,
            device="cpu",
            compute_type="int8"
        )

        ui_set(voice_var, "Escuchar comando")
        ui_set(status_var, "Whisper listo.")

        print("Whisper cargado correctamente.")

    except Exception as exc:
        ui_set(voice_var, "Escuchar comando")
        ui_error("Error cargando Whisper", str(exc))


def normalize_whisper_text(text):
    t = text.lower().strip()

    # Quitar puntuación simple
    for char in [".", ",", "!", "?", ";", ":"]:
        t = t.replace(char, "")

    corrections = {
        "señarla": "señala",
        "señalar": "señala",
        "senala": "señala",
        "senalar": "señala",

        "apuntar": "apunta",

        "cerrar": "cierra",
        "sierra": "cierra",
        "sierra la mano": "cierra la mano",

        "abrir": "abre",

        "puno": "puño",
    }

    return corrections.get(t, t)


def transcribe_audio(audio):
    if WHISPER_MODEL is None:
        raise RuntimeError(
            "Whisper todavía no está cargado."
        )

    audio = np.squeeze(audio).astype(np.float32)

    segments, info = WHISPER_MODEL.transcribe(
        audio,
        language="es",
        beam_size=5,
        vad_filter=True,
        initial_prompt=(
            "Comandos para una mano robótica PSYONIC. "
            "Ejemplos: abre la mano, cierra la mano, "
            "haz un puño, señala, apunta, "
            "regresa a la posición inicial."
        )
    )

    text = " ".join(
        segment.text
        for segment in segments
    ).strip()

    return text


# ============================================================
# OPENAI / LLM
# ============================================================

def get_llm_client():
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "No se encontró OPENAI_API_KEY."
        )

    return OpenAI()


def interpret_with_llm(text):
    client = get_llm_client()

    prompt = f"""
Eres el intérprete de comandos de una PSYONIC Ability Hand física.

La entrada puede provenir de reconocimiento de voz mediante Whisper
y puede contener pequeños errores de transcripción.

Interpreta la intención dentro del contexto de una mano robótica.

Devuelve EXACTAMENTE UNA etiqueta:

MANO_ABIERTA
PUNO
SENALAR
HOME
NO_VALIDO

Significado:
- MANO_ABIERTA: abrir o extender la mano y los dedos.
- PUNO: cerrar la mano o formar un puño.
- SENALAR: señalar o apuntar con el dedo índice.
- HOME: regresar a la posición inicial.
- NO_VALIDO: cualquier otra instrucción.

Reglas:
- Devuelve únicamente una etiqueta.
- No devuelvas explicación.
- No devuelvas código.
- No devuelvas ángulos.
- Interpreta pequeños errores fonéticos o de transcripción.
- Si la intención no es clara, devuelve NO_VALIDO.

Instrucción:
{text}
""".strip()

    response = client.responses.create(
        model=MODEL,
        input=prompt
    )

    label = response.output_text.strip().upper()

    label = (
        label
        .replace("`", "")
        .replace('"', "")
        .replace("'", "")
    )

    label = label.splitlines()[0].strip()

    if label not in VALID_GESTURES:
        return "NO_VALIDO"

    return label


# ============================================================
# CONTROL DE LA MANO
# ============================================================

def clamp_target(target):
    safe = []

    for i, value in enumerate(target):
        lo = HOME[i] + SAFE_OFFSET_LIMITS[i][0]
        hi = HOME[i] + SAFE_OFFSET_LIMITS[i][1]

        safe.append(
            max(lo, min(value, hi))
        )

    return safe


def verify_position(target):
    with SERIAL_LOCK:
        actual = HAND_CLIENT.hand.get_position()

    errors = [
        abs(target[i] - actual[i])
        for i in range(6)
    ]

    max_error = max(errors)

    success = all(
        error <= POSITION_TOLERANCE
        for error in errors
    )

    return success, actual, errors, max_error


def stop_hand():
    STOP_EVENT.set()

    if HAND_CLIENT is None:
        status_var.set(
            "STOP: la mano no está conectada."
        )
        return

    def worker():
        try:
            with SERIAL_LOCK:
                current = HAND_CLIENT.hand.get_position()
                HAND_CLIENT.set_position(current)

            ui_set(
                result_var,
                "STOP ACTIVADO"
            )

            ui_set(
                status_var,
                "Movimiento detenido."
            )

        except Exception as exc:
            ui_error(
                "Error STOP",
                str(exc)
            )

    threading.Thread(
        target=worker,
        daemon=True
    ).start()


def connect_hand():
    global HAND_CLIENT, HOME

    if HAND_CLIENT is not None:
        status_var.set(
            "La mano ya está conectada."
        )
        return

    status_var.set(
        "Conectando con PSYONIC..."
    )

    def worker():
        global HAND_CLIENT, HOME

        try:
            client = AHSerialClient()

            time.sleep(2)

            with SERIAL_LOCK:
                home = client.hand.get_position()

            HAND_CLIENT = client
            HOME = home

            print(
                "Posición HOME:",
                [round(x, 2) for x in HOME]
            )

            ui_set(
                connection_var,
                "● PSYONIC conectada"
            )

            ui_set(
                status_var,
                "Conexión correcta."
            )

        except Exception as exc:
            HAND_CLIENT = None
            HOME = None

            ui_set(
                connection_var,
                "● Sin conexión"
            )

            ui_error(
                "Error de conexión",
                str(exc)
            )

    threading.Thread(
        target=worker,
        daemon=True
    ).start()


def motion_worker(label, offsets):
    global MOTION_THREAD

    try:
        STOP_EVENT.clear()

        raw_target = [
            HOME[i] + offsets[i]
            for i in range(6)
        ]

        target = clamp_target(raw_target)

        ui_set(
            result_var,
            label
        )

        ui_set(
            status_var,
            "Ejecutando gesto..."
        )

        print()
        print(label)
        print(
            "Objetivo:",
            [round(x, 2) for x in target]
        )

        with SERIAL_LOCK:
            HAND_CLIENT.set_position(target)

        elapsed = 0.0

        while elapsed < SETTLE_TIME:
            if STOP_EVENT.is_set():
                print(
                    "Movimiento detenido por STOP."
                )
                return

            time.sleep(0.05)
            elapsed += 0.05

        success, actual, errors, max_error = (
            verify_position(target)
        )

        print(
            "Posición real:",
            [round(x, 2) for x in actual]
        )

        print(
            "Error:",
            [round(x, 2) for x in errors]
        )

        if success:
            ui_set(
                status_var,
                f"Gesto confirmado. "
                f"Error máx.: {max_error:.2f}"
            )
        else:
            ui_set(
                status_var,
                f"Gesto fuera de tolerancia. "
                f"Error máx.: {max_error:.2f}"
            )

    except Exception as exc:
        ui_error(
            "Error de movimiento",
            str(exc)
        )

    finally:
        MOTION_THREAD = None


def start_motion(label, offsets):
    global MOTION_THREAD

    if HAND_CLIENT is None or HOME is None:
        ui_warning(
            "Mano no conectada",
            "Primero conecta la mano."
        )
        return

    if (
        MOTION_THREAD is not None
        and MOTION_THREAD.is_alive()
    ):
        ui_set(
            status_var,
            "Ya hay un movimiento en ejecución."
        )
        return

    MOTION_THREAD = threading.Thread(
        target=motion_worker,
        args=(label, offsets),
        daemon=True
    )

    MOTION_THREAD.start()


def send_home():
    if HAND_CLIENT is None or HOME is None:
        return

    STOP_EVENT.set()

    def worker():
        try:
            with SERIAL_LOCK:
                HAND_CLIENT.set_position(HOME)

            ui_set(
                result_var,
                "LLM → HOME"
            )

            ui_set(
                status_var,
                "Regresando a HOME."
            )

        except Exception as exc:
            ui_error(
                "Error HOME",
                str(exc)
            )

    threading.Thread(
        target=worker,
        daemon=True
    ).start()


def send_gesture(gesture):
    if gesture == "HOME":
        send_home()
        return

    if gesture in GESTURE_OFFSETS:
        start_motion(
            f"LLM → {gesture}",
            GESTURE_OFFSETS[gesture]
        )
        return

    ui_set(
        result_var,
        "LLM → NO_VALIDO"
    )

    ui_set(
        status_var,
        "No se ejecutó ningún movimiento."
    )


# ============================================================
# PROCESAMIENTO DE INSTRUCCIONES
# ============================================================

def process_instruction(instruction):
    instruction = instruction.strip()

    if not instruction:
        ui_set(
            status_var,
            "No se recibió ninguna instrucción."
        )
        return

    exact = instruction.lower()

    if exact in SECRET_GESTURES:
        start_motion(
            "Gesto ejecutado",
            SECRET_GESTURES[exact]
        )
        return

    ui_set(
        result_var,
        "Consultando LLM..."
    )

    ui_set(
        status_var,
        "Interpretando la instrucción..."
    )

    try:
        gesture = interpret_with_llm(
            instruction
        )

        print(
            f'Usuario: "{instruction}" '
            f'-> LLM: {gesture}'
        )

        if gesture == "NO_VALIDO":
            ui_set(
                result_var,
                "LLM → NO_VALIDO"
            )

            ui_set(
                status_var,
                "La instrucción no corresponde "
                "a un gesto permitido."
            )

            return

        root.after(
            0,
            lambda: send_gesture(gesture)
        )

    except Exception as exc:
        ui_set(
            result_var,
            "Error de LLM"
        )

        ui_error(
            "Error consultando el LLM",
            str(exc)
        )


def interpret_and_execute(event=None):
    if HAND_CLIENT is None:
        messagebox.showwarning(
            "Mano no conectada",
            "Primero conecta la mano."
        )
        return

    instruction = (
        command_var
        .get()
        .strip()
    )

    threading.Thread(
        target=process_instruction,
        args=(instruction,),
        daemon=True
    ).start()


# ============================================================
# VOZ CON WHISPER
# ============================================================

def listen_voice():
    if HAND_CLIENT is None:
        messagebox.showwarning(
            "Mano no conectada",
            "Primero conecta la mano."
        )
        return

    if WHISPER_MODEL is None:
        messagebox.showwarning(
            "Whisper no está listo",
            "Espera a que el modelo de voz termine de cargar."
        )
        return

    ui_set(
        voice_var,
        "Escuchando..."
    )

    ui_set(
        status_var,
        "Habla ahora."
    )

    def worker():
        try:
            # Grabar audio directamente en memoria
            audio = sd.rec(
                int(
                    RECORD_SECONDS
                    * SAMPLE_RATE
                ),
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="float32",
                device=MICROPHONE
            )

            sd.wait()

            ui_set(
                voice_var,
                "Procesando voz..."
            )

            ui_set(
                status_var,
                "Whisper está transcribiendo..."
            )

            raw_text = transcribe_audio(
                audio
            )

            if not raw_text:
                ui_set(
                    voice_var,
                    "Escuchar comando"
                )

                ui_set(
                    status_var,
                    "No se detectó voz."
                )

                return

            corrected_text = (
                normalize_whisper_text(
                    raw_text
                )
            )

            print(
                "Whisper:",
                raw_text
            )

            if (
                corrected_text
                != raw_text.lower().strip()
            ):
                print(
                    "Texto corregido:",
                    corrected_text
                )

            root.after(
                0,
                lambda: command_var.set(
                    corrected_text
                )
            )

            ui_set(
                voice_var,
                "Escuchar comando"
            )

            ui_set(
                status_var,
                f'Escuchado: "{corrected_text}"'
            )

            threading.Thread(
                target=process_instruction,
                args=(corrected_text,),
                daemon=True
            ).start()

        except Exception as exc:
            ui_set(
                voice_var,
                "Escuchar comando"
            )

            ui_error(
                "Error de voz",
                str(exc)
            )

    threading.Thread(
        target=worker,
        daemon=True
    ).start()


# ============================================================
# CIERRE
# ============================================================

def close_app():
    global HAND_CLIENT

    STOP_EVENT.set()

    if HAND_CLIENT is not None:
        try:
            with SERIAL_LOCK:
                if HOME is not None:
                    HAND_CLIENT.set_position(
                        HOME
                    )

                    time.sleep(0.5)

                HAND_CLIENT.close()

        except Exception:
            pass

    root.destroy()


# ============================================================
# INTERFAZ
# ============================================================

root = tk.Tk()

root.title(
    "PSYONIC Ability Hand + LLM + Whisper"
)

root.geometry(
    "800x600"
)

root.minsize(
    720,
    540
)

root.protocol(
    "WM_DELETE_WINDOW",
    close_app
)

style = ttk.Style()

style.configure(
    "Title.TLabel",
    font=("Arial", 18, "bold")
)

style.configure(
    "Result.TLabel",
    font=("Arial", 15, "bold")
)

style.configure(
    "Stop.TButton",
    font=("Arial", 13, "bold")
)

main = ttk.Frame(
    root,
    padding=24
)

main.pack(
    fill="both",
    expand=True
)

ttk.Label(
    main,
    text=(
        "Lenguaje natural / voz → "
        "Whisper → LLM → PSYONIC Ability Hand"
    ),
    style="Title.TLabel"
).pack(
    anchor="w"
)


connection_var = tk.StringVar(
    value="● Sin conexión"
)

ttk.Label(
    main,
    textvariable=connection_var
).pack(
    anchor="w",
    pady=(10, 8)
)


top_buttons = ttk.Frame(
    main
)

top_buttons.pack(
    fill="x",
    pady=(0, 18)
)


ttk.Button(
    top_buttons,
    text="Conectar mano",
    command=connect_hand
).pack(
    side="left"
)


ttk.Button(
    top_buttons,
    text="HOME",
    command=send_home
).pack(
    side="left",
    padx=(10, 0)
)


ttk.Button(
    top_buttons,
    text="STOP",
    command=stop_hand,
    style="Stop.TButton"
).pack(
    side="right"
)


input_frame = ttk.Frame(
    main
)

input_frame.pack(
    fill="x"
)


command_var = tk.StringVar()


entry = ttk.Entry(
    input_frame,
    textvariable=command_var,
    font=("Arial", 13)
)

entry.pack(
    side="left",
    fill="x",
    expand=True,
    padx=(0, 10)
)

entry.bind(
    "<Return>",
    interpret_and_execute
)


ttk.Button(
    input_frame,
    text="Interpretar y ejecutar",
    command=interpret_and_execute
).pack(
    side="right"
)


voice_var = tk.StringVar(
    value="Escuchar comando"
)


ttk.Button(
    main,
    textvariable=voice_var,
    command=listen_voice
).pack(
    pady=(18, 4)
)


ttk.Label(
    main,
    text=(
        "Presiona el botón, habla durante "
        f"{RECORD_SECONDS} segundos y Whisper "
        "ejecutará el comando."
    )
).pack()


ttk.Separator(
    main
).pack(
    fill="x",
    pady=22
)


result_var = tk.StringVar(
    value="LLM → —"
)

status_var = tk.StringVar(
    value="Cargando Whisper..."
)


ttk.Label(
    main,
    textvariable=result_var,
    style="Result.TLabel"
).pack(
    pady=(0, 10)
)


ttk.Label(
    main,
    textvariable=status_var,
    wraplength=700,
    justify="center"
).pack()


entry.focus()


# Cargar Whisper una sola vez al iniciar
threading.Thread(
    target=load_whisper,
    daemon=True
).start()


root.mainloop()
