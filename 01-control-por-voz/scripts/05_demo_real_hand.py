import tkinter as tk
from tkinter import ttk, messagebox
import time
from ah_wrapper import AHSerialClient

client = None
home = None

GESTURE_OFFSETS = {
    "MANO ABIERTA": [-20, -20, -20, -20, -15, +10],
    "PUÑO":         [+25, +25, +25, +25, +18, -12],
    "SEÑALAR":      [-15, +25, +25, +25, +12,  -8],
}

def interpret_command(text):
    command = text.lower().strip()
    if not command:
        return None
    if "abre" in command or "mano abierta" in command:
        return "MANO ABIERTA"
    if "puño" in command or "puno" in command or "cierra" in command:
        return "PUÑO"
    if "señala" in command or "senala" in command or "apunta" in command:
        return "SEÑALAR"
    return None

def connect_hand():
    global client, home
    if client is not None:
        status_var.set("La mano ya está conectada.")
        return
    try:
        status_var.set("Conectando con PSYONIC...")
        root.update_idletasks()
        client = AHSerialClient()
        time.sleep(2)
        home = client.hand.get_position()
        status_var.set("Conectada correctamente.")
        connection_var.set("● PSYONIC conectada")
        print("Posición base:", home)
    except Exception as e:
        client = None
        home = None
        connection_var.set("● Sin conexión")
        status_var.set("No se pudo conectar.")
        messagebox.showerror("Error de conexión", f"No se pudo conectar con la PSYONIC Ability Hand.\n\n{e}")

def send_gesture(gesture):
    global client, home
    if client is None or home is None:
        messagebox.showwarning("Mano no conectada", "Primero presiona 'Conectar mano'.")
        return
    offsets = GESTURE_OFFSETS[gesture]
    target = [home[i] + offsets[i] for i in range(6)]
    result_var.set(f"Gesto detectado: {gesture}")
    status_var.set(f"Ejecutando {gesture}...")
    print(f"{gesture}: {[round(x, 2) for x in target]}")
    try:
        client.set_position(target)
        status_var.set(f"{gesture} ejecutado.")
    except Exception as e:
        status_var.set("Error al mover la mano.")
        messagebox.showerror("Error", str(e))

def interpret_and_execute(event=None):
    gesture = interpret_command(command_var.get())
    if gesture is None:
        result_var.set("Gesto detectado: DESCONOCIDO")
        status_var.set('Prueba con "abre la mano", "haz un puño" o "señala".')
        return
    send_gesture(gesture)

def go_home():
    global client, home
    if client is None or home is None:
        return
    try:
        client.set_position(home)
        result_var.set("Gesto detectado: HOME")
        status_var.set("Mano regresada a posición inicial.")
    except Exception as e:
        messagebox.showerror("Error", str(e))

def close_app():
    global client
    if client is not None:
        try:
            if home is not None:
                client.set_position(home)
                time.sleep(0.8)
            client.close()
        except Exception:
            pass
    root.destroy()

root = tk.Tk()
root.title("PSYONIC - Lenguaje natural a gesto")
root.geometry("720x500")
root.minsize(640, 450)
root.protocol("WM_DELETE_WINDOW", close_app)

style = ttk.Style()
style.configure("Title.TLabel", font=("Arial", 18, "bold"))
style.configure("Result.TLabel", font=("Arial", 15, "bold"))

main = ttk.Frame(root, padding=24)
main.pack(fill="both", expand=True)

ttk.Label(main, text="Lenguaje natural → PSYONIC Ability Hand", style="Title.TLabel").pack(anchor="w")
ttk.Label(main, text="Escribe una instrucción y la mano física ejecutará el gesto correspondiente.").pack(anchor="w", pady=(5, 15))

connection_var = tk.StringVar(value="● Sin conexión")
ttk.Label(main, textvariable=connection_var).pack(anchor="w", pady=(0, 8))
ttk.Button(main, text="Conectar mano", command=connect_hand).pack(anchor="w", pady=(0, 18))

input_frame = ttk.Frame(main)
input_frame.pack(fill="x")

command_var = tk.StringVar()
entry = ttk.Entry(input_frame, textvariable=command_var, font=("Arial", 13))
entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
entry.bind("<Return>", interpret_and_execute)

ttk.Button(input_frame, text="Interpretar y ejecutar", command=interpret_and_execute).pack(side="right")

ttk.Separator(main).pack(fill="x", pady=22)

result_var = tk.StringVar(value="Gesto detectado: —")
status_var = tk.StringVar(value="Esperando conexión.")

ttk.Label(main, textvariable=result_var, style="Result.TLabel").pack(pady=(0, 10))
ttk.Label(main, textvariable=status_var, wraplength=620, justify="center").pack(pady=(0, 20))

buttons = ttk.Frame(main)
buttons.pack()

ttk.Button(buttons, text="Mano abierta", command=lambda: send_gesture("MANO ABIERTA")).grid(row=0, column=0, padx=5)
ttk.Button(buttons, text="Puño", command=lambda: send_gesture("PUÑO")).grid(row=0, column=1, padx=5)
ttk.Button(buttons, text="Señalar", command=lambda: send_gesture("SEÑALAR")).grid(row=0, column=2, padx=5)
ttk.Button(buttons, text="Home", command=go_home).grid(row=0, column=3, padx=5)

ttk.Label(main, text='Prueba: "abre la mano" · "haz un puño" · "señala"', font=("Arial", 10, "italic")).pack(pady=(25, 0))

entry.focus()
root.mainloop()
