import os
import time
import tkinter as tk
from tkinter import ttk, messagebox

from ah_wrapper import AHSerialClient
from openai import OpenAI


# ============================================================
# PSYONIC Ability Hand + LLM
# Lenguaje natural -> LLM -> gesto -> mano física
# ============================================================

MODEL = "gpt-5.6-luna"

HAND_CLIENT = None
HOME = None

# Gestos normales ya probados físicamente
GESTURE_OFFSETS = {
    "MANO_ABIERTA": [-20, -20, -20, -20, -15, +10],
    "PUNO":         [+25, +25, +25, +25, +18, -12],
    "SENALAR":      [-15, +25, +25, +25, +12,  -8],
}

VALID_GESTURES = set(GESTURE_OFFSETS) | {"HOME", "NO_VALIDO"}


def get_llm_client():
    """Crea el cliente de OpenAI usando OPENAI_API_KEY."""
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "No se encontró OPENAI_API_KEY.\n\n"
            "Configura la variable de entorno antes de ejecutar el programa."
        )

    return OpenAI()


def interpret_with_llm(text):
    """
    El LLM actúa como una caja negra:
    recibe lenguaje natural y devuelve SOLO una etiqueta permitida.
    """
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
- Si la instrucción no corresponde claramente a un gesto permitido, devuelve NO_VALIDO.

Instrucción del usuario:
{text}
""".strip()

    response = client.responses.create(
        model=MODEL,
        input=prompt,
    )

    label = response.output_text.strip().upper()

    # Limpieza defensiva por si el modelo agrega formato.
    label = label.replace("`", "").replace('"', "").replace("'", "")
    label = label.splitlines()[0].strip()

    if label not in VALID_GESTURES:
        return "NO_VALIDO"

    return label


def connect_hand():
    global HAND_CLIENT, HOME

    if HAND_CLIENT is not None:
        status_var.set("La mano ya está conectada.")
        return

    try:
        status_var.set("Conectando con PSYONIC...")
        root.update_idletasks()

        HAND_CLIENT = AHSerialClient()
        time.sleep(2)

        HOME = HAND_CLIENT.hand.get_position()

        connection_var.set("● PSYONIC conectada")
        status_var.set("Conexión correcta.")
        print("Posición base:", HOME)

    except Exception as exc:
        HAND_CLIENT = None
        HOME = None
        connection_var.set("● Sin conexión")
        status_var.set("No se pudo conectar con la mano.")
        messagebox.showerror("Error de conexión", str(exc))


def send_pose(label, offsets):
    global HAND_CLIENT, HOME

    if HAND_CLIENT is None or HOME is None:
        messagebox.showwarning(
            "Mano no conectada",
            "Primero presiona 'Conectar mano'."
        )
        return

    target = [HOME[i] + offsets[i] for i in range(6)]

    result_var.set(label)
    status_var.set("Ejecutando gesto...")

    print(f"{label}: {[round(x, 2) for x in target]}")

    try:
        HAND_CLIENT.set_position(target)
        status_var.set("Gesto ejecutado correctamente.")
    except Exception as exc:
        status_var.set("Error durante el movimiento.")
        messagebox.showerror("Error de movimiento", str(exc))


def send_gesture(gesture):
    global HAND_CLIENT, HOME

    if HAND_CLIENT is None or HOME is None:
        messagebox.showwarning(
            "Mano no conectada",
            "Primero presiona 'Conectar mano'."
        )
        return

    if gesture == "HOME":
        HAND_CLIENT.set_position(HOME)
        result_var.set("LLM → HOME")
        status_var.set("La mano regresó a la posición inicial.")
        return

    if gesture not in GESTURE_OFFSETS:
        result_var.set("LLM → NO_VALIDO")
        status_var.set("No se ejecutó ningún movimiento.")
        return

    send_pose(f"LLM → {gesture}", GESTURE_OFFSETS[gesture])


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

    # Easter eggs ocultos: solo coincidencia exacta
    exact = instruction.lower()

    if exact == "fuk u":
        send_pose(
            "Gesto ejecutado",
            [
                +25,   # índice cerrado
                -15,   # medio extendido
                +25,   # anular cerrado
                +25,   # meñique cerrado
                +15,   # pulgar hacia palma
                -10,   # pulgar hacia dentro
            ]
        )
        return

    if exact == "spider":
        send_pose(
            "Gesto ejecutado",
            [
                -15,   # índice extendido
                +25,   # medio cerrado
                +25,   # anular cerrado
                -15,   # meñique extendido
                +15,   # pulgar hacia palma
                -10,   # pulgar hacia dentro
            ]
        )
        return

    try:
        result_var.set("Consultando LLM...")
        status_var.set("Interpretando la instrucción...")
        root.update_idletasks()

        gesture = interpret_with_llm(instruction)

        print(f'Usuario: "{instruction}" -> LLM: {gesture}')

        if gesture == "NO_VALIDO":
            result_var.set("LLM → NO_VALIDO")
            status_var.set(
                "La instrucción no corresponde a un gesto permitido. "
                "La mano no se movió."
            )
            return

        send_gesture(gesture)

    except Exception as exc:
        result_var.set("Error de LLM")
        status_var.set("No se ejecutó ningún movimiento.")
        messagebox.showerror(
            "Error consultando el LLM",
            str(exc)
        )


def go_home():
    if HAND_CLIENT is not None and HOME is not None:
        send_gesture("HOME")


def close_app():
    global HAND_CLIENT

    if HAND_CLIENT is not None:
        try:
            if HOME is not None:
                HAND_CLIENT.set_position(HOME)
                time.sleep(0.8)
            HAND_CLIENT.close()
        except Exception:
            pass

    root.destroy()


# ============================================================
# INTERFAZ
# ============================================================

root = tk.Tk()
root.title("PSYONIC Ability Hand + LLM")
root.geometry("760x520")
root.minsize(680, 470)
root.protocol("WM_DELETE_WINDOW", close_app)

style = ttk.Style()
style.configure("Title.TLabel", font=("Arial", 18, "bold"))
style.configure("Result.TLabel", font=("Arial", 15, "bold"))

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
        "El LLM interpreta la instrucción y selecciona únicamente "
        "uno de los gestos autorizados."
    )
).pack(anchor="w", pady=(5, 16))

connection_var = tk.StringVar(value="● Sin conexión")
ttk.Label(main, textvariable=connection_var).pack(anchor="w", pady=(0, 8))

ttk.Button(
    main,
    text="Conectar mano",
    command=connect_hand
).pack(anchor="w", pady=(0, 18))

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
    wraplength=650,
    justify="center"
).pack(pady=(0, 20))

ttk.Button(
    main,
    text="HOME / posición inicial",
    command=go_home
).pack()

ttk.Label(
    main,
    text=(
        'Ejemplos: "abre completamente la mano" · '
        '"cierra todos los dedos" · '
        '"apunta hacia adelante" · '
        '"regresa a la posición inicial"'
    ),
    font=("Arial", 10, "italic"),
    wraplength=650,
    justify="center"
).pack(pady=(24, 0))

ttk.Label(
    main,
    text=(
        "Gestos permitidos: MANO_ABIERTA · PUNO · SENALAR · HOME\n"
        "Cualquier otra instrucción se clasifica como NO_VALIDO y no mueve la mano."
    ),
    font=("Arial", 9)
).pack(pady=(16, 0))

entry.focus()
root.mainloop()
