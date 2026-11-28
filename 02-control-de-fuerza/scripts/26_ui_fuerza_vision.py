"""
26_ui_fuerza_vision.py - Interfaz con botones para apretar el Morf a una fuerza
objetivo mientras la camara lo mide. Hace lo mismo que el 25, pero sin escribir
opciones en la consola.

Uso:
    py 26_ui_fuerza_vision.py

En la ventana:
  1. "Conectar mano"  -> conecta, gira el pulgar y hace la tara.
  2. Acomoda el Morf (que se vea completo en el recuadro de la camara).
  3. Elige el objetivo y presiona "Apretar".
     Al presionar, toma la altura del Morf sin apretar como referencia,
     aprieta, sostiene y luego abre sola.
  4. Cada corrida aparece en la tabla de abajo y se guarda en
     resultados/resumen_fuerza_vision.csv (mas su CSV y 3 fotos).
  "STOP / Abrir" detiene lo que este haciendo y abre el pulgar.

Necesita en la misma carpeta: 21_apretar_a_fuerza.py, 24_vision_morf.py,
25_fuerza_vision.py y perfil_corriente.csv.
"""
import os
os.environ["SIN_VENTANA"] = "1"          # la imagen se muestra dentro de esta ventana

import argparse
import base64
import csv
import importlib.util
import queue
import sys
import threading
import time
import tkinter as tk
from collections import deque
from datetime import datetime
from tkinter import messagebox, ttk

import cv2
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))


def cargar(nombre):
    ruta = os.path.join(AQUI, nombre)
    if not os.path.exists(ruta):
        sys.exit(f"Falta {nombre} en esta carpeta ({AQUI}).")
    spec = importlib.util.spec_from_file_location("m" + nombre[:2], ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


m25 = cargar("25_fuerza_vision.py")
f21, v24, Vision = m25.f21, m25.v24, m25.Vision
COLORES = m25.COLORES
a_newtons, texto_newtons = m25.a_newtons, m25.texto_newtons
CANAL, ADELANTO = f21.CANAL, f21.ADELANTO
OBJETIVO_MAX = 0.5        # con solo el pulgar no pasa de ~0.5 (ver corrida de 0.6)
VIDEO_W, VIDEO_H = 800, 450


# --------------------------------------------------------------------------
# Control de la mano (corre en un hilo aparte, un trabajo a la vez)
# --------------------------------------------------------------------------
class Mano:
    def __init__(self, vision, avisar):
        self.vision = vision
        self.avisar = avisar                 # funcion(texto) para la barra de estado
        self.client = None
        self.home = self.base = self.tara = self.perfil = None
        self.stop = threading.Event()
        self.trabajos = queue.Queue()
        self.vivo = {"estado": "desconectada", "fuerza": None, "pos": None}
        threading.Thread(target=self._bucle, daemon=True).start()

    def pedir(self, funcion, *a):
        self.trabajos.put((funcion, a))

    def _bucle(self):
        while True:
            funcion, a = self.trabajos.get()
            if funcion is None:
                return
            try:
                funcion(*a)
            except Exception as e:           # que la ventana no se trabe
                self.vivo["estado"] = "error"
                self.avisar(f"Error: {e}")

    # ---- trabajos ----
    def conectar(self, puerto, rot):
        if self.client is not None:
            self.avisar("La mano ya está conectada.")
            return
        self.avisar("Conectando la mano...")
        self.vivo["estado"] = "conectando"
        try:
            self.perfil = f21.cargar_perfil(os.path.join(AQUI, "perfil_corriente.csv"))
        except FileNotFoundError:
            self.vivo["estado"] = "desconectada"
            self.avisar("Falta perfil_corriente.csv: corre primero py 22_perfil_corriente.py")
            return
        from ah_wrapper import AHSerialClient
        self.client = (AHSerialClient(port=puerto, baud_rate=460800) if puerto
                       else AHSerialClient())
        t0 = time.time()
        while (self.client.hand.get_position() is None or self.client.hand.get_fsr() is None) \
                and time.time() - t0 < 5:
            time.sleep(0.1)
        if self.client.hand.get_position() is None:
            self.client.close()
            self.client = None
            self.vivo["estado"] = "desconectada"
            self.avisar("La mano no respondió. Revisa el cable y el puerto.")
            return
        self.home = list(self.client.hand.get_position())
        self.base = list(self.home)
        self._girar(rot)
        self.avisar("Tara: no toques la mano 1 s...")
        muestras = []
        t0 = time.time()
        while time.time() - t0 < 1.0:
            muestras.append(list(self.client.hand.get_fsr()))
            time.sleep(0.02)
        self.tara = [sum(m[k] for m in muestras) / len(muestras) for k in range(30)]
        self.vivo["estado"] = "lista"
        self.vision.texto = "Mano lista: acomoda el Morf y presiona Apretar"
        self.avisar("Mano conectada. Acomoda el Morf y presiona Apretar.")

    def _girar(self, rot):
        rot = max(-100.0, min(0.0, rot))
        if abs(self.base[5] - rot) > 0.5:
            self.base[5] = rot
            self.avisar(f"Girando el pulgar a {rot:.0f}...")
            self.client.set_position(self.base)
            time.sleep(1.5)

    def abrir(self):
        if self.client is not None:
            self.client.set_position(self.base)
            self.vivo["estado"] = "lista"
            self.vision.texto = "Abierta"

    def cerrar(self):
        if self.client is not None:
            self.client.set_position(self.home)
            time.sleep(1.0)
            self.client.close()
            self.client = None

    def apretar(self, cfg, al_terminar):
        if self.client is None:
            self.avisar("Primero conecta la mano.")
            return
        faltan = [d for d in cfg["dedos"] if d not in self.perfil]
        if faltan:
            self.avisar(f"El perfil no incluye {faltan}. Corre el 22 con esos dedos.")
            return
        self.stop.clear()
        self._girar(cfg["rot"])
        args = argparse.Namespace(senal="corriente", metrica="max", dedos=cfg["dedos"])
        objetivo = cfg["objetivo"]
        tol = max(0.02, 0.1 * objetivo)
        contacto = min(0.2, 0.5 * objetivo)
        paso, paso_fino, ganancia = 0.5, 0.15, 0.5
        max_avance, fuerza_max, timeout = 50.0, 6.0, 25.0
        dedos, base, client = cfg["dedos"], self.base, self.client

        os.makedirs("resultados", exist_ok=True)
        sello = datetime.now().strftime("%Y%m%d_%H%M%S")
        ruta = os.path.join("resultados", f"fuerza_vision_{sello}.csv")
        self.vision.sello = sello

        alto_ref = self.vision.fijar_referencia()
        self.vision.foto("inicio")
        if not alto_ref:
            self.avisar("OJO: la cámara no ve el Morf; la compresión saldrá vacía.")

        def renglon(w, t, est, F, fd, objetivo_pos):
            pos = client.hand.get_position()
            cur = client.hand.get_current() or [0] * 6
            w.writerow([f"{t:.3f}", est, objetivo, f"{F:.4f}"] +
                       [f"{v:.4f}" for v in fd] +
                       [f"{pos[CANAL[d]]:.3f}" for d in dedos] +
                       [f"{objetivo_pos[CANAL[d]]:.3f}" for d in dedos] +
                       [f"{cur[CANAL[d]]:.4f}" for d in dedos] + self.vision.fila())
            self.vivo["pos"] = pos[CANAL[dedos[0]]]

        def mostrar(est, F):
            comp = self.vision.compresion()
            self.vivo.update(estado=est, fuerza=F)
            self.vision.texto = (f"{est}  fuerza {F:.2f}{texto_newtons(F)}/{objetivo}"
                                 + ("" if comp is None else f"  comp {comp:.0f}%"))

        objetivo_pos = list(base)
        estado = "acercando"
        hold, comp_hold, F = [], [], 0.0
        ventana = deque(maxlen=5)
        t_ini = time.perf_counter()
        t_en_rango = None
        self.avisar(f"Apretando a {objetivo}...")
        with open(ruta, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["t_s", "estado", "objetivo", "fuerza_filtrada"] +
                       [f"F_{d}" for d in dedos] + [f"pos_{d}" for d in dedos] +
                       [f"cmd_{d}" for d in dedos] + [f"corriente_{d}" for d in dedos] +
                       ["alto_px", "ancho_px", "compresion_pct"] + [f"pct_{c}" for c in COLORES])
            # --- acercar y apretar (misma logica que el 21) ---
            while True:
                t = time.perf_counter() - t_ini
                fd = f21.senal_dedos(args, client, self.tara, self.home, self.perfil)
                F_crudo = sum(fd)
                ventana.append(F_crudo)
                F = sum(ventana) / len(ventana)
                error = objetivo - F
                if estado == "acercando" and t > 0.3 and F >= contacto:
                    estado = "apretando"
                if self.stop.is_set():
                    estado = "DETENIDO"
                elif F_crudo > fuerza_max:
                    estado = "ABORTO_FUERZA"
                elif t > timeout:
                    estado = "ABORTO_TIEMPO"
                elif estado == "apretando" and abs(error) <= tol:
                    t_en_rango = t_en_rango if t_en_rango is not None else t
                    if t - t_en_rango >= 0.5:
                        estado = "LISTO"
                else:
                    t_en_rango = None
                    p = paso if estado == "acercando" else max(-paso_fino, min(paso_fino, ganancia * error))
                    real = client.hand.get_position()
                    for d in dedos:
                        c = CANAL[d]
                        nuevo = min(objetivo_pos[c] + p, real[c] + ADELANTO)
                        objetivo_pos[c] = max(base[c], min(nuevo, base[c] + max_avance))
                    if error > 0 and all(real[CANAL[d]] >= base[CANAL[d]] + max_avance - 1 for d in dedos):
                        estado = "ABORTO_RECORRIDO"
                    client.set_position(objetivo_pos)
                renglon(w, t, estado, F, fd, objetivo_pos)
                mostrar(estado, F)
                if estado not in ("acercando", "apretando"):
                    break
                time.sleep(0.05 if estado == "apretando" else 0.02)

            # --- sostener corrigiendo ---
            if estado == "LISTO":
                self.avisar(f"Objetivo alcanzado. Sosteniendo {cfg['sostener']:.0f} s...")
                time.sleep(0.2)
                self.vision.foto("listo")
                t_h = time.perf_counter()
                corrigiendo = False
                while time.perf_counter() - t_h < cfg["sostener"] and not self.stop.is_set():
                    fd = f21.senal_dedos(args, client, self.tara, self.home, self.perfil)
                    F_crudo = sum(fd)
                    ventana.append(F_crudo)
                    F = sum(ventana) / len(ventana)
                    hold.append(F)
                    comp = self.vision.compresion()
                    if comp is not None:
                        comp_hold.append(comp)
                    if F_crudo > fuerza_max:
                        estado = "ABORTO_FUERZA"
                        break
                    error = objetivo - F
                    if abs(error) > tol:
                        corrigiendo = True
                    elif abs(error) < tol / 3:
                        corrigiendo = False
                    if corrigiendo:
                        p = max(-paso_fino, min(paso_fino, ganancia * error))
                        real = client.hand.get_position()
                        for d in dedos:
                            c = CANAL[d]
                            nuevo = min(objetivo_pos[c] + p, real[c] + ADELANTO)
                            objetivo_pos[c] = max(base[c], min(nuevo, base[c] + max_avance))
                        client.set_position(objetivo_pos)
                    renglon(w, time.perf_counter() - t_ini, "sosteniendo", F, fd, objetivo_pos)
                    mostrar("sosteniendo", F)
                    time.sleep(0.05)
                if self.stop.is_set():
                    estado = "DETENIDO"
                self.vision.foto("final")
            else:
                self.vision.foto("aborto")

        pos_fin = client.hand.get_position()
        # abrir para que el Morf regrese a su forma
        client.set_position(base)
        self.vivo["estado"] = "lista"

        res = {
            "objetivo": objetivo, "resultado": estado,
            "fuerza": float(np.mean(hold)) if hold else None,
            "compresion": float(np.mean(comp_hold)) if comp_hold else None,
            "pos": pos_fin[CANAL[dedos[0]]], "alto_ref": alto_ref, "csv": ruta,
        }
        ruta_res = os.path.join("resultados", "resumen_fuerza_vision.csv")
        nuevo = not os.path.exists(ruta_res)
        with open(ruta_res, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if nuevo:
                w.writerow(["fecha", "objetivo", "resultado", "fuerza_prom_sostenida",
                            "compresion_prom_pct", "ref_px", "eje", "pos_final", "csv",
                            "fuerza_N_estimada"])
            w.writerow([sello, objetivo, estado,
                        "" if res["fuerza"] is None else f"{res['fuerza']:.3f}",
                        "" if res["compresion"] is None else f"{res['compresion']:.1f}",
                        "" if not alto_ref else f"{alto_ref:.0f}", self.vision.eje,
                        f"{res['pos']:.2f}", ruta,
                        "" if a_newtons(res["fuerza"]) is None else f"{a_newtons(res['fuerza']):.2f}"])
        if estado == "LISTO":
            texto = (f"Listo: fuerza {res['fuerza']:.3f}{texto_newtons(res['fuerza'])}"
                     + ("" if res["compresion"] is None else f", compresión {res['compresion']:.1f} %")
                     + ". Abrí el pulgar; acomoda el Morf para la siguiente.")
        else:
            texto = f"Terminó como {estado}. Abrí el pulgar."
        self.vision.texto = texto
        self.avisar(texto)
        al_terminar(res)


# --------------------------------------------------------------------------
# Ventana
# --------------------------------------------------------------------------
class App:
    def __init__(self, root, camara, video):
        self.root = root
        root.title("PSYONIC Ability Hand - Fuerza + Visión (Morf)")
        root.geometry("1240x760")
        root.minsize(1100, 700)
        root.protocol("WM_DELETE_WINDOW", self.cerrar)

        st = ttk.Style()
        st.configure("Title.TLabel", font=("Arial", 18, "bold"))
        st.configure("Big.TLabel", font=("Arial", 15, "bold"))
        st.configure("TLabel", font=("Arial", 11))
        st.configure("TButton", font=("Arial", 11))
        st.configure("Go.TButton", font=("Arial", 14, "bold"))
        st.configure("Stop.TButton", font=("Arial", 14, "bold"), foreground="#b00020")
        st.configure("Treeview", font=("Arial", 10), rowheight=22)
        st.configure("Treeview.Heading", font=("Arial", 10, "bold"))

        main = ttk.Frame(root, padding=14)
        main.pack(fill="both", expand=True)

        # --- izquierda: camara + lectura en vivo ---
        izq = ttk.Frame(main)
        izq.pack(side="left", fill="both", expand=True)
        self.video = tk.Label(izq, bg="black", width=VIDEO_W, height=VIDEO_H)
        self.video.pack(anchor="nw")
        self.lectura = tk.StringVar(value="Cámara: iniciando...")
        ttk.Label(izq, textvariable=self.lectura, style="Big.TLabel").pack(anchor="w", pady=(10, 4))
        self.estado = tk.StringVar(value="Presiona 'Conectar mano' para empezar.")
        ttk.Label(izq, textvariable=self.estado, wraplength=VIDEO_W).pack(anchor="w")

        ttk.Label(izq, text="Corridas", style="Big.TLabel").pack(anchor="w", pady=(12, 4))
        cols = ("obj", "res", "fza", "comp", "pos")
        self.tabla = ttk.Treeview(izq, columns=cols, show="headings", height=6)
        for c, t, wd in zip(cols, ("Objetivo", "Resultado", "Fuerza sostenida",
                                   "Compresión (%)", "Posición pulgar"),
                            (100, 160, 160, 160, 160)):
            self.tabla.heading(c, text=t)
            self.tabla.column(c, width=wd, anchor="center")
        self.tabla.pack(anchor="w", fill="x")

        # --- derecha: controles ---
        der = ttk.Frame(main, padding=(18, 0, 0, 0))
        der.pack(side="right", fill="y")
        ttk.Label(der, text="Fuerza + Visión", style="Title.TLabel").pack(anchor="w")
        ttk.Label(der, text="Morf parado, azul abajo, pulgar arriba").pack(anchor="w", pady=(0, 12))

        fila = ttk.Frame(der)
        fila.pack(fill="x", pady=4)
        ttk.Label(fila, text="Puerto (vacío = auto):").pack(side="left")
        self.puerto = tk.StringVar(value="")
        ttk.Entry(fila, textvariable=self.puerto, width=8).pack(side="left", padx=6)
        self.b_con = ttk.Button(der, text="Conectar mano", command=self.conectar)
        self.b_con.pack(fill="x", pady=(4, 14))

        ttk.Separator(der).pack(fill="x", pady=4)
        ttk.Label(der, text="Objetivo de fuerza", style="Big.TLabel").pack(anchor="w", pady=(8, 2))
        self.objetivo = tk.DoubleVar(value=0.3)
        fila = ttk.Frame(der)
        fila.pack(fill="x")
        ttk.Spinbox(fila, from_=0.05, to=OBJETIVO_MAX, increment=0.05, width=6,
                    textvariable=self.objetivo, font=("Arial", 14), format="%.2f").pack(side="left")
        for v in (0.2, 0.3, 0.4, 0.5):
            ttk.Button(fila, text=f"{v}", width=4,
                       command=lambda v=v: self.objetivo.set(v)).pack(side="left", padx=2)
        ttk.Label(der, text=f"Máximo {OBJETIVO_MAX} con solo el pulgar").pack(anchor="w", pady=(2, 0))
        ttk.Label(der, text="Equivale a: 0.2≈1.9 N · 0.3≈2.3 N · 0.4≈2.7 N · 0.5≈3.1 N",
                  foreground="#555").pack(anchor="w", pady=(0, 10))

        ttk.Label(der, text="Dedos que aprietan").pack(anchor="w")
        self.dedos = {}
        fila = ttk.Frame(der)
        fila.pack(fill="x", pady=(0, 8))
        for d in f21.DEDOS:
            v = tk.BooleanVar(value=(d == "pulgar"))
            self.dedos[d] = v
            ttk.Checkbutton(fila, text=d, variable=v).pack(side="left")

        fila = ttk.Frame(der)
        fila.pack(fill="x", pady=3)
        ttk.Label(fila, text="Rotación del pulgar:").pack(side="left")
        self.rot = tk.DoubleVar(value=-90)
        ttk.Spinbox(fila, from_=-100, to=0, increment=5, width=6,
                    textvariable=self.rot).pack(side="left", padx=6)
        fila = ttk.Frame(der)
        fila.pack(fill="x", pady=3)
        ttk.Label(fila, text="Sostener (s):").pack(side="left")
        self.sostener = tk.DoubleVar(value=5)
        ttk.Spinbox(fila, from_=1, to=30, increment=1, width=6,
                    textvariable=self.sostener).pack(side="left", padx=6)

        self.b_go = ttk.Button(der, text="Apretar", style="Go.TButton", command=self.apretar)
        self.b_go.pack(fill="x", pady=(18, 6), ipady=8)
        ttk.Button(der, text="STOP / Abrir", style="Stop.TButton",
                   command=self.parar).pack(fill="x", ipady=8)
        ttk.Label(der, text="Resultados en la carpeta 'resultados'",
                  foreground="#555").pack(anchor="w", pady=(16, 0))

        # --- camara y mano ---
        self.vision = Vision(camara, video, "resultados", datetime.now().strftime("%Y%m%d_%H%M%S"))
        os.makedirs("resultados", exist_ok=True)
        self.vision.start()
        self.mano = Mano(self.vision, self.avisar)
        self.imagen = None
        self.ocupado = False
        self.root.after(100, self.refrescar)

    # ---- utilidades ----
    def avisar(self, texto):
        self.root.after(0, self.estado.set, texto)

    def refrescar(self):
        if self.vision.error:
            self.lectura.set(f"Cámara: {self.vision.error}")
        frame = self.vision.frame_vis
        if frame is not None:
            h, w = frame.shape[:2]
            esc = min(VIDEO_W / w, VIDEO_H / h)
            img = cv2.resize(frame, (int(w * esc), int(h * esc)))
            ok, png = cv2.imencode(".png", img)
            if ok:
                self.imagen = tk.PhotoImage(data=base64.b64encode(png.tobytes()))
                self.video.configure(image=self.imagen, width=img.shape[1], height=img.shape[0])
            v = self.mano.vivo
            comp = self.vision.compresion()
            partes = [f"Mano: {v['estado']}"]
            if v["fuerza"] is not None:
                partes.append(f"Fuerza {v['fuerza']:.3f}{texto_newtons(v['fuerza'])}")
            partes.append("Compresión: " + ("--" if comp is None else f"{comp:.1f} %"))
            if v["pos"] is not None:
                partes.append(f"Pulgar {v['pos']:.1f}")
            self.lectura.set("   |   ".join(partes))
        self.root.after(66, self.refrescar)

    def cfg(self):
        try:
            obj = float(self.objetivo.get())
            rot = float(self.rot.get())
            sost = float(self.sostener.get())
        except (tk.TclError, ValueError):
            messagebox.showwarning("Valor inválido", "Revisa objetivo, rotación y sostener.")
            return None
        dedos = [d for d, v in self.dedos.items() if v.get()]
        if not dedos:
            messagebox.showwarning("Sin dedos", "Elige al menos un dedo.")
            return None
        if not 0.05 <= obj <= OBJETIVO_MAX:
            messagebox.showwarning("Objetivo", f"El objetivo debe estar entre 0.05 y {OBJETIVO_MAX}.")
            return None
        return {"objetivo": round(obj, 3), "rot": rot, "sostener": sost, "dedos": dedos}

    # ---- botones ----
    def conectar(self):
        try:
            rot = float(self.rot.get())
        except (tk.TclError, ValueError):
            rot = -90
        self.mano.pedir(self.mano.conectar, self.puerto.get().strip() or None, rot)

    def apretar(self):
        if self.ocupado:
            return
        c = self.cfg()
        if c is None:
            return
        if self.mano.client is None:
            self.estado.set("Primero conecta la mano.")
            return
        self.ocupado = True
        self.b_go.state(["disabled"])
        self.mano.pedir(self.mano.apretar, c, lambda r: self.root.after(0, self.terminado, r))

    def terminado(self, r):
        self.ocupado = False
        self.b_go.state(["!disabled"])
        self.tabla.insert("", "end", values=(
            r["objetivo"], r["resultado"],
            "--" if r["fuerza"] is None else f"{r['fuerza']:.3f}{texto_newtons(r['fuerza'])}",
            "--" if r["compresion"] is None else f"{r['compresion']:.1f}",
            f"{r['pos']:.1f}"))

    def parar(self):
        self.mano.stop.set()
        self.mano.pedir(self.mano.abrir)
        if not self.ocupado:
            self.estado.set("Pulgar abierto.")

    def cerrar(self):
        self.mano.stop.set()
        self.estado.set("Regresando a HOME y cerrando...")
        self.mano.pedir(self.mano.cerrar)
        self.mano.pedir(None)

        def fin():
            if not self.mano.trabajos.empty() and time.time() - t0 < 5:
                self.root.after(100, fin)
                return
            self.vision.parar.set()
            self.root.after(300, self.root.destroy)
        t0 = time.time()
        self.root.after(200, fin)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camara", type=int, default=None)
    ap.add_argument("--video", default=None, help=argparse.SUPPRESS)   # solo pruebas
    ap.add_argument("--s-min", type=int, default=v24.S_MIN)
    ap.add_argument("--v-min", type=int, default=v24.V_MIN)
    args = ap.parse_args()
    v24.S_MIN, v24.V_MIN = args.s_min, args.v_min
    root = tk.Tk()
    App(root, args.camara, args.video)
    root.mainloop()


if __name__ == "__main__":
    main()
