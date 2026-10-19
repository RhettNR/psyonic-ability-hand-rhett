import os
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from ah_wrapper import AHSerialClient
from openai import OpenAI


MODEL = "gpt-5.6-luna"

HAND_CLIENT = None
HOME = None

STOP_EVENT = threading.Event()
SERIAL_LOCK = threading.Lock()
MOTION_THREAD = None

GESTURE_OFFSETS = {
    "MANO_ABIERTA": [-20, -20, -20, -20, -15, +10],
    "PUNO":         [+25, +25, +25, +25, +18, -12],
    "SENALAR":      [-15, +25, +25, +25, +12,  -8],
}

SECRET_GESTURES = {
    "fuk u": [+25, -15, +25, +25, +15, -10],
    "spider": [-15, +25, +25, -15, +15, -10],
}

VALID_GESTURES = set(GESTURE_OFFSETS) | {"HOME", "NO_VALIDO"}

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


def ui_set(var, value):
    root.after(0, lambda: var.set(value))


def ui_error(title, message):
    root.after(0, lambda: messagebox.showerror(title, message))


def ui_warning(title, message):
    root.after(0, lambda: messagebox.showwarning(title, message))


def get_llm_client():
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "No se encontró OPENAI_API_KEY.\n\n"
            "Configura la variable de entorno antes de ejecutar el programa."
        )
    return OpenAI()


def interpret_with_llm(text):
    text = text.strip()
    if not text:
        return "NO_VALIDO"

    client = get_llm_client()

    prompt = f"""
Eres el intérprete de comandos de una PSYONIC Ability Hand física.

Clasifica la instrucción del usuario en EXACTAMENTE UNA de estas etiquetas:

MANO_ABIERTA
PUNO
SENALAR
HOME
NO_VALIDO

Significado:
- MANO_ABIERTA: abrir/extender la mano y los dedos.
- PUNO: cerrar la mano o formar un puño.
- SENALAR: señalar/apuntar con el dedo índice.
- HOME: regresar a la postura inicial.
- NO_VALIDO: cualquier otra petición o una instrucción ambigua.

Reglas de seguridad:
- Devuelve únicamente una de las cinco etiquetas.
- No inventes nuevos movimientos.
- No devuelvas ángulos, código ni explicaciones.
- Si la instrucción no corresponde claramente a un gesto permitido,
  devuelve NO_VALIDO.

Instrucción del usuario:
{text}
""".strip()

    response = client.responses.create(
        model=MODEL,
        input=prompt,
    )

    label = response.output_text.strip().upper()
    label = label.replace("`", "").replace('"', "").replace("'", "")
    label = label.splitlines()[0].strip()

    if label not in VALID_GESTURES:
        return "NO_VALIDO"

    return label


def clamp_target(target):
    if HOME is None:
        raise RuntimeError("HOME no está definido.")

    safe_target = []
    was_clamped = False

    for i, value in enumerate(target):
        min_offset, max_offset = SAFE_OFFSET_LIMITS[i]
        low = HOME[i] + min_offset
        high = HOME[i] + max_offset

        clamped = max(low, min(value, high))

        if abs(clamped - value) > 1e-9:
            was_clamped = True

        safe_target.append(clamped)

    return safe_target, was_clamped


def verify_position(target):
    with SERIAL_LOCK:
        actual = HAND_CLIENT.hand.get_position()

    errors = [abs(target[i] - actual[i]) for i in range(6)]
    max_error = max(errors)
    mean_error = sum(errors) / len(errors)

    success = all(error <= POSITION_TOLERANCE for error in errors)

    return success, actual, errors, max_error, mean_error


def stop_hand():
    """
    STOP inmediato de software:
    1) activa STOP_EVENT para cancelar la lógica del movimiento
    2) lee la posición actual
    3) manda esa misma posición como nuevo objetivo
    """
    STOP_EVENT.set()

    if HAND_CLIENT is None:
        status_var.set("STOP: la mano no está conectada.")
        return

    status_var.set("STOP solicitado...")

    def stop_worker():
        try:
            with SERIAL_LOCK:
                current = HAND_CLIENT.hand.get_position()
                HAND_CLIENT.set_position(current)

            print("\nSTOP -> posición retenida:")
            print([round(x, 2) for x in current])

            ui_set(result_var, "STOP ACTIVADO")
            ui_set(
                status_var,
                "Movimiento interrumpido. Manteniendo posición actual."
            )

        except Exception as exc:
            ui_set(status_var, "Error al ejecutar STOP.")
            ui_error("Error STOP", str(exc))

    threading.Thread(target=stop_worker, daemon=True).start()


def connect_hand():
    global HAND_CLIENT, HOME

    if HAND_CLIENT is not None:
        status_var.set("La mano ya está conectada.")
        return

    status_var.set("Conectando con PSYONIC...")

    def connect_worker():
        global HAND_CLIENT, HOME

        try:
            client = AHSerialClient()
            time.sleep(2)

            with SERIAL_LOCK:
                home = client.hand.get_position()

            HAND_CLIENT = client
            HOME = home

            print("Posición HOME:")
            print([round(x, 2) for x in HOME])

            ui_set(connection_var, "● PSYONIC conectada")
            ui_set(status_var, "Conexión correcta.")

        except Exception as exc:
            HAND_CLIENT = None
            HOME = None

            ui_set(connection_var, "● Sin conexión")
            ui_set(status_var, "No se pudo conectar con la mano.")
            ui_error("Error de conexión", str(exc))

    threading.Thread(target=connect_worker, daemon=True).start()


def motion_worker(label, offsets):
    global MOTION_THREAD

    try:
        STOP_EVENT.clear()

        raw_target = [HOME[i] + offsets[i] for i in range(6)]
        target, was_clamped = clamp_target(raw_target)

        ui_set(result_var, label)

        if was_clamped:
            ui_set(
                status_var,
                "Objetivo ajustado a los límites seguros."
            )
        else:
            ui_set(status_var, "Ejecutando gesto...")

        print(f"\n{label}")
        print("Objetivo solicitado:",
              [round(x, 2) for x in raw_target])
        print("Objetivo seguro:",
              [round(x, 2) for x in target])

        with SERIAL_LOCK:
            HAND_CLIENT.set_position(target)

        # La GUI sigue libre mientras este hilo espera.
        elapsed = 0.0
        interval = 0.05

        while elapsed < SETTLE_TIME:
            if STOP_EVENT.is_set():
                print("Movimiento/verificación cancelado por STOP.")
                return

            time.sleep(interval)
            elapsed += interval

        if STOP_EVENT.is_set():
            return

        success, actual, errors, max_error, mean_error = verify_position(target)

        print("Posición real:",
              [round(x, 2) for x in actual])
        print("Error por canal:",
              [round(x, 2) for x in errors])
        print(
            f"Error máximo: {max_error:.2f} | "
            f"Error promedio: {mean_error:.2f}"
        )

        if success:
            ui_set(
                status_var,
                f"Gesto confirmado. Error máximo: {max_error:.2f}"
            )
        else:
            ui_set(
                status_var,
                f"Gesto ejecutado, pero fuera de tolerancia. "
                f"Error máximo: {max_error:.2f}"
            )

    except Exception as exc:
        ui_set(status_var, "Error durante el movimiento.")
        ui_error("Error de movimiento", str(exc))

    finally:
        MOTION_THREAD = None


def start_motion(label, offsets):
    global MOTION_THREAD

    if HAND_CLIENT is None or HOME is None:
        ui_warning(
            "Mano no conectada",
            "Primero presiona 'Conectar mano'."
        )
        return

    if MOTION_THREAD is not None and MOTION_THREAD.is_alive():
        status_var.set(
            "Ya hay un movimiento en ejecución. "
            "Usa STOP antes de iniciar otro."
        )
        return

    MOTION_THREAD = threading.Thread(
        target=motion_worker,
        args=(label, offsets),
        daemon=True
    )
    MOTION_THREAD.start()


def send_gesture(gesture):
    if gesture == "HOME":
        send_home()
        return

    if gesture not in GESTURE_OFFSETS:
        result_var.set("LLM → NO_VALIDO")
        status_var.set("No se ejecutó ningún movimiento.")
        return

    start_motion(
        f"LLM → {gesture}",
        GESTURE_OFFSETS[gesture]
    )


def send_home():
    if HAND_CLIENT is None or HOME is None:
        return

    STOP_EVENT.set()

    def home_worker():
        try:
            with SERIAL_LOCK:
                HAND_CLIENT.set_position(HOME)

            time.sleep(SETTLE_TIME)

            success, actual, errors, max_error, mean_error = verify_position(HOME)

            print("\nHOME")
            print("Posición real:",
                  [round(x, 2) for x in actual])
            print("Error:",
                  [round(x, 2) for x in errors])

            ui_set(result_var, "LLM → HOME")

            if success:
                ui_set(
                    status_var,
                    f"HOME confirmado. Error máximo: {max_error:.2f}"
                )
            else:
                ui_set(
                    status_var,
                    f"HOME enviado, pero fuera de tolerancia. "
                    f"Error máximo: {max_error:.2f}"
                )

        except Exception as exc:
            ui_error("Error HOME", str(exc))

    threading.Thread(target=home_worker, daemon=True).start()


def interpret_and_execute(event=None):
    instruction = command_var.get().strip()

    if not instruction:
        status_var.set("Escribe una instrucción.")
        return

    if HAND_CLIENT is None:
        messagebox.showwarning(
            "Mano no conectada",
            "Primero presiona 'Conectar mano'."
        )
        return

    exact = instruction.lower()

    if exact in SECRET_GESTURES:
        start_motion(
            "Gesto ejecutado",
            SECRET_GESTURES[exact]
        )
        return

    status_var.set("Interpretando la instrucción...")
    result_var.set("Consultando LLM...")

    def llm_worker():
        try:
            gesture = interpret_with_llm(instruction)

            print(
                f'Usuario: "{instruction}" -> LLM: {gesture}'
            )

            if gesture == "NO_VALIDO":
                ui_set(result_var, "LLM → NO_VALIDO")
                ui_set(
                    status_var,
                    "La instrucción no corresponde a un gesto permitido. "
                    "La mano no se movió."
                )
                return

            root.after(0, lambda: send_gesture(gesture))

        except Exception as exc:
            ui_set(result_var, "Error de LLM")
            ui_set(status_var, "No se ejecutó ningún movimiento.")
            ui_error("Error consultando el LLM", str(exc))

    threading.Thread(target=llm_worker, daemon=True).start()


def close_app():
    global HAND_CLIENT

    STOP_EVENT.set()

    if HAND_CLIENT is not None:
        try:
            with SERIAL_LOCK:
                if HOME is not None:
                    HAND_CLIENT.set_position(HOME)
                    time.sleep(0.5)

                HAND_CLIENT.close()

        except Exception:
            pass

    root.destroy()


root = tk.Tk()
root.title("PSYONIC Ability Hand + LLM - Safe Control")
root.geometry("780x560")
root.minsize(700, 500)
root.protocol("WM_DELETE_WINDOW", close_app)

style = ttk.Style()
style.configure("Title.TLabel", font=("Arial", 18, "bold"))
style.configure("Result.TLabel", font=("Arial", 15, "bold"))
style.configure("Stop.TButton", font=("Arial", 13, "bold"))

main = ttk.Frame(root, padding=24)
main.pack(fill="both", expand=True)

ttk.Label(
    main,
    text="Lenguaje natural → LLM → PSYONIC Ability Hand",
    style="Title.TLabel"
).pack(anchor="w")

ttk.Label(
    main,
    text=(
        "Control con límites de seguridad, STOP y "
        "verificación de posición."
    )
).pack(anchor="w", pady=(5, 16))

connection_var = tk.StringVar(value="● Sin conexión")
ttk.Label(
    main,
    textvariable=connection_var
).pack(anchor="w", pady=(0, 8))

top_buttons = ttk.Frame(main)
top_buttons.pack(fill="x", pady=(0, 18))

ttk.Button(
    top_buttons,
    text="Conectar mano",
    command=connect_hand
).pack(side="left")

ttk.Button(
    top_buttons,
    text="HOME",
    command=send_home
).pack(side="left", padx=(10, 0))

ttk.Button(
    top_buttons,
    text="STOP",
    command=stop_hand,
    style="Stop.TButton"
).pack(side="right")

input_frame = ttk.Frame(main)
input_frame.pack(fill="x")

command_var = tk.StringVar()

entry = ttk.Entry(
    input_frame,
    textvariable=command_var,
    font=("Arial", 13)
)
entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
entry.bind("<Return>", interpret_and_execute)

ttk.Button(
    input_frame,
    text="Interpretar con LLM y ejecutar",
    command=interpret_and_execute
).pack(side="right")

ttk.Separator(main).pack(fill="x", pady=22)

result_var = tk.StringVar(value="LLM → —")
status_var = tk.StringVar(value="Esperando conexión.")

ttk.Label(
    main,
    textvariable=result_var,
    style="Result.TLabel"
).pack(pady=(0, 10))

ttk.Label(
    main,
    textvariable=status_var,
    wraplength=680,
    justify="center"
).pack(pady=(0, 20))

ttk.Label(
    main,
    text=(
        'Ejemplos: "abre completamente la mano" · '
        '"cierra todos los dedos" · '
        '"apunta hacia adelante" · '
        '"regresa a la posición inicial"'
    ),
    font=("Arial", 10, "italic"),
    wraplength=680,
    justify="center"
).pack(pady=(24, 0))

ttk.Label(
    main,
    text=(
        "Los objetivos articulares son limitados automáticamente "
        "antes de enviarse a la mano."
    ),
    font=("Arial", 9)
).pack(pady=(16, 0))

entry.focus()
root.mainloop()
