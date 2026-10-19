import tkinter as tk
from tkinter import ttk

GESTURES = {
    "MANO ABIERTA": {
        "emoji": "✋",
        "examples": [
            "abre la mano",
            "abre los dedos",
            "extiende los dedos",
            "deja la mano abierta",
            "mano abierta",
        ],
        "keywords": ["abre", "abierta", "extiende", "estira"],
    },
    "PUÑO": {
        "emoji": "✊",
        "examples": [
            "haz un puño",
            "cierra la mano",
            "cierra todos los dedos",
            "forma un puño",
            "mano cerrada",
        ],
        "keywords": ["puño", "cierra", "cerrada"],
    },
    "SEÑALAR": {
        "emoji": "☝️",
        "examples": [
            "señala",
            "apunta con el índice",
            "levanta el dedo índice",
            "quiero señalar",
            "extiende el índice",
        ],
        "keywords": ["señala", "señalar", "apunta", "índice", "indice"],
    },
}

def normalize(text):
    return " ".join(text.lower().strip().split())

def interpret_command(text):
    command = normalize(text)
    if not command:
        return None, "Escribe una instrucción primero."

    for gesture, data in GESTURES.items():
        for example in data["examples"]:
            ex = normalize(example)
            if command == ex or ex in command:
                return gesture, f'La instrucción coincide con una forma conocida de "{gesture}".'

    best_gesture = None
    best_score = 0

    for gesture, data in GESTURES.items():
        score = sum(1 for word in data["keywords"] if word in command)
        if score > best_score:
            best_score = score
            best_gesture = gesture

    if best_gesture:
        return best_gesture, f'Se detectaron palabras relacionadas con "{best_gesture}".'

    return None, "No se pudo asociar la instrucción con un gesto conocido."

def run_demo(event=None):
    text = command_var.get()
    gesture, reason = interpret_command(text)

    if gesture:
        result_var.set(f"Gesto detectado: {gesture}")
        emoji_var.set(GESTURES[gesture]["emoji"])
        reason_var.set(reason)
        status_var.set("✓ Instrucción interpretada correctamente")
    else:
        result_var.set("Gesto detectado: DESCONOCIDO")
        emoji_var.set("❓")
        reason_var.set(reason)
        status_var.set("Intenta con otra frase.")

def use_example(text):
    command_var.set(text)
    run_demo()

root = tk.Tk()
root.title("Demo PSYONIC - Lenguaje Natural a Gesto")
root.geometry("720x560")
root.minsize(640, 500)

style = ttk.Style()
style.configure("Title.TLabel", font=("Arial", 18, "bold"))
style.configure("Subtitle.TLabel", font=("Arial", 11))
style.configure("Result.TLabel", font=("Arial", 15, "bold"))
style.configure("Status.TLabel", font=("Arial", 10))

main = ttk.Frame(root, padding=24)
main.pack(fill="both", expand=True)

ttk.Label(main, text="Lenguaje natural → Gesto de mano", style="Title.TLabel").pack(anchor="w")
ttk.Label(
    main,
    text="Escribe una instrucción como si estuvieras hablando con la mano robótica.",
    style="Subtitle.TLabel",
).pack(anchor="w", pady=(4, 18))

input_frame = ttk.Frame(main)
input_frame.pack(fill="x")

command_var = tk.StringVar()
entry = ttk.Entry(input_frame, textvariable=command_var, font=("Arial", 13))
entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
entry.bind("<Return>", run_demo)

ttk.Button(input_frame, text="Interpretar", command=run_demo).pack(side="right")

ttk.Separator(main).pack(fill="x", pady=20)

result_var = tk.StringVar(value="Gesto detectado: —")
emoji_var = tk.StringVar(value="🤖")
reason_var = tk.StringVar(value="Esperando una instrucción...")
status_var = tk.StringVar(value="")

ttk.Label(main, textvariable=result_var, style="Result.TLabel").pack()
tk.Label(main, textvariable=emoji_var, font=("Arial", 82)).pack(pady=12)
ttk.Label(main, textvariable=reason_var, wraplength=620, justify="center").pack(pady=(0, 8))
ttk.Label(main, textvariable=status_var, style="Status.TLabel").pack()

ttk.Separator(main).pack(fill="x", pady=20)

ttk.Label(main, text="Ejemplos rápidos:", font=("Arial", 11, "bold")).pack(anchor="w", pady=(0, 8))

examples_frame = ttk.Frame(main)
examples_frame.pack(fill="x")

examples = ["Abre la mano", "Haz un puño", "Apunta con el índice"]

for i, example in enumerate(examples):
    ttk.Button(
        examples_frame,
        text=example,
        command=lambda e=example: use_example(e),
    ).grid(row=0, column=i, padx=5, sticky="ew")
    examples_frame.columnconfigure(i, weight=1)

ttk.Label(
    main,
    text="Flujo: instrucción → interpretación → gesto → futura ejecución en MuJoCo / PSYONIC",
    font=("Arial", 9, "italic"),
).pack(side="bottom", pady=(20, 0))

entry.focus()
root.mainloop()
