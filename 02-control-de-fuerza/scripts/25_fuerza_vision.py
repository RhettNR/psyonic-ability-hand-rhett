"""
25_fuerza_vision.py - Aprieta el Morf a una fuerza objetivo (como el 21) y al
mismo tiempo lo mide con la camara (como el 24).

Que hace:
  - Prende la camara y la deja fija (exposicion, balance y enfoque).
  - Conecta la mano, hace la tara y te pide acomodar el Morf.
  - Cuando das Enter, toma la ALTURA DE REFERENCIA del Morf (sin apretar).
  - Aprieta hasta la fuerza objetivo y la sostiene, igual que el 21.
  - En cada renglon del CSV guarda la fuerza, la posicion del dedo Y lo que ve
    la camara: alto, ancho, compresion en % y porcentaje de cada color.
  - Guarda una foto al llegar al objetivo (LISTO) y otra al final.
  - Agrega un renglon a resultados/resumen_fuerza_vision.csv con el resumen
    de la corrida, para ir armando la tabla fuerza contra compresion.

Necesita en la misma carpeta: 21_apretar_a_fuerza.py, 24_vision_morf.py y
perfil_corriente.csv (si usas --senal corriente).

Uso (la configuracion que funciona con el Morf parado y el pulgar arriba):
    py 25_fuerza_vision.py --dedos pulgar --senal corriente --objetivo 0.3 --rot-pulgar -90 --sostener 5

Acepta las mismas opciones que el 21, mas:
    --camara 0|1       que camara usar (por defecto prueba la 1 y luego la 0)
    --s-min / --v-min  umbrales de color de la vision (por defecto los del 24)
"""
import argparse
import csv
import importlib.util
import os
import sys
import threading
import time
from collections import deque
from datetime import datetime

import cv2
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))


def cargar(nombre):
    ruta = os.path.join(AQUI, nombre)
    if not os.path.exists(ruta):
        sys.exit(f"Falta {nombre} en esta carpeta ({AQUI}).")
    spec = importlib.util.spec_from_file_location(nombre[:-3].replace("_", ""), ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


f21 = cargar("21_apretar_a_fuerza.py")
v24 = cargar("24_vision_morf.py")
COLORES = list(v24.COLORES)

# Calibracion con bascula de cocina (23 nov 2026): pulgar a rotacion -90
# empujando el plato de la bascula sobre la palma, 3 repeticiones por objetivo.
#   0.2 -> 1.81 N   0.3 -> 2.38 N   0.4 -> 2.79 N   0.5 -> 3.02 N
# Ajuste lineal: N = 4.04 * unidades + 1.09  (R^2 = 0.90, error tipico 0.17 N).
# Solo es valido dentro del rango medido (0.2 a 0.5 unidades).
CAL_A, CAL_B = 4.04, 1.09
CAL_MIN, CAL_MAX = 0.15, 0.55


def a_newtons(F):
    """Convierte unidades de corriente a Newtons (None fuera del rango calibrado)."""
    if F is None or not (CAL_MIN <= F <= CAL_MAX):
        return None
    return CAL_A * F + CAL_B


def texto_newtons(F):
    n = a_newtons(F)
    return "" if n is None else f" (~{n:.1f} N)"


# --------------------------------------------------------------------------
# Camara en un hilo aparte: mide todo el tiempo y muestra la ventana
# --------------------------------------------------------------------------
class Vision(threading.Thread):
    def __init__(self, camara, video, carpeta, sello):
        super().__init__(daemon=True)
        self.camara, self.video = camara, video
        self.carpeta, self.sello = carpeta, sello
        self.lock = threading.Lock()
        self.listo = threading.Event()
        self.parar = threading.Event()
        self.error = None
        self.hist = deque(maxlen=5)          # suavizado del alto
        self.hist_w = deque(maxlen=5)        # suavizado del ancho
        self.recientes = deque()             # (t, alto, ancho) del ultimo medio segundo
        # La compresion se mide a lo largo del EJE del Morf (su lado mas largo
        # sin apretar). Se decide al fijar la referencia: si el Morf se ve
        # acostado en la imagen, el eje es el ancho; si se ve parado, el alto.
        self.eje = "alto"
        self.dims = (None, None)             # (alto, ancho) suavizados
        self.medida = None                   # ultima medicion
        self.alto_suave = None
        self.alto_ref = None
        self.frame_vis = None
        self.texto = ""                      # linea extra (estado de la mano)

    def compresion(self):
        with self.lock:
            if self.alto_ref and self.alto_suave:
                return 100.0 * (1 - self.alto_suave / self.alto_ref)
        return None

    def fijar_referencia(self):
        """Altura de referencia = mediana del ultimo medio segundo."""
        with self.lock:
            if not self.recientes:
                self.alto_ref = None
                return None
            alto = float(np.median([a for _, a, _ in self.recientes]))
            ancho = float(np.median([w for _, _, w in self.recientes]))
            self.eje = "ancho" if ancho > alto else "alto"
            self.alto_ref = max(alto, ancho)
            self.alto_suave = self.alto_ref
            return self.alto_ref

    def foto(self, sufijo):
        with self.lock:
            img = None if self.frame_vis is None else self.frame_vis.copy()
        if img is not None:
            ruta = os.path.join(self.carpeta, f"fuerza_vision_{self.sello}_{sufijo}.jpg")
            cv2.imwrite(ruta, img)
            return ruta

    def fila(self):
        """Columnas de vision para el CSV de la mano."""
        with self.lock:
            r = self.medida
            if r is None:
                return ["", "", ""] + [""] * len(COLORES)
            comp = (100.0 * (1 - self.alto_suave / self.alto_ref)
                    if self.alto_ref and self.alto_suave else None)
            return ([f"{r['alto_px']:.1f}", f"{r['ancho_px']:.1f}",
                     "" if comp is None else f"{comp:.1f}"] +
                    [f"{r['frac'][c]:.1f}" for c in COLORES])

    def run(self):
        try:
            if self.video:
                cap = cv2.VideoCapture(self.video)
                if not cap.isOpened():
                    raise RuntimeError(f"No pude abrir {self.video}")
            else:
                cap = v24.abrir_camara(self.camara)
                v24.configurar_camara(cap)
        except BaseException as e:          # abrir_camara usa sys.exit
            self.error = str(e) or "No encontre la camara"
            self.listo.set()
            return
        self.listo.set()
        t0 = time.time()
        while not self.parar.is_set():
            ok, frame = cap.read()
            if not ok:
                if self.video:              # en pruebas: repetir el ultimo cuadro
                    time.sleep(0.03)
                    continue
                break
            r = v24.medir(frame)
            ahora = time.time()
            with self.lock:
                self.medida = r
                if r is not None:
                    self.hist.append(r["alto_px"])
                    self.hist_w.append(r["ancho_px"])
                    alto = float(np.median(self.hist))
                    ancho = float(np.median(self.hist_w))
                    self.dims = (alto, ancho)
                    self.alto_suave = ancho if self.eje == "ancho" else alto
                    self.recientes.append((ahora, alto, ancho))
                while self.recientes and ahora - self.recientes[0][0] > 0.5:
                    self.recientes.popleft()
                comp = (100.0 * (1 - self.alto_suave / self.alto_ref)
                        if self.alto_ref and self.alto_suave and r is not None else None)
                vis = v24.dibujar(frame, r, comp, ahora - t0)
                if self.alto_ref is None:
                    # tapar el "compresion: midiendo..." del 24 antes de escribir
                    cv2.rectangle(vis, (8, 46), (620, 76), (0, 0, 0), -1)
                    cv2.putText(vis, "compresion: se mide al empezar a apretar", (15, 67),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 6)
                    cv2.putText(vis, "compresion: se mide al empezar a apretar", (15, 67),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
                if self.texto:
                    y = vis.shape[0] - 20
                    cv2.putText(vis, self.texto, (15, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 5)
                    cv2.putText(vis, self.texto, (15, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
                self.frame_vis = vis
            if not os.environ.get("SIN_VENTANA"):
                cv2.imshow("Morf - fuerza + vision", vis)
                cv2.waitKey(1)
            if self.video:
                time.sleep(1 / 30)
        cap.release()
        if not os.environ.get("SIN_VENTANA"):
            cv2.destroyAllWindows()


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--objetivo", type=float, required=True)
    ap.add_argument("--dedos", nargs="+", default=["pulgar"], choices=f21.DEDOS)
    ap.add_argument("--metrica", choices=["max", "suma"], default="max")
    ap.add_argument("--senal", choices=["fsr", "corriente"], default="corriente")
    ap.add_argument("--combinar", choices=["promedio", "suma", "max"], default=None)
    ap.add_argument("--tolerancia", type=float, default=None)
    ap.add_argument("--paso", type=float, default=0.5)
    ap.add_argument("--paso-fino", type=float, default=0.15)
    ap.add_argument("--ganancia", type=float, default=0.5)
    ap.add_argument("--contacto", type=float, default=0.2)
    ap.add_argument("--max-avance", type=float, default=50.0)
    ap.add_argument("--fuerza-max", type=float, default=6.0)
    ap.add_argument("--timeout", type=float, default=25.0)
    ap.add_argument("--sostener", type=float, default=5.0)
    ap.add_argument("--sostener-fijo", action="store_true")
    ap.add_argument("--puerto", default=None)
    ap.add_argument("--pre", type=float, nargs=6, default=None,
                    metavar=("IND", "MED", "ANU", "MEN", "P_FLEX", "P_ROT"))
    ap.add_argument("--rot-pulgar", type=float, default=None)
    ap.add_argument("--camara", type=int, default=None)
    ap.add_argument("--video", default=None, help=argparse.SUPPRESS)  # solo pruebas
    ap.add_argument("--s-min", type=int, default=v24.S_MIN)
    ap.add_argument("--v-min", type=int, default=v24.V_MIN)
    args = ap.parse_args()
    v24.S_MIN, v24.V_MIN = args.s_min, args.v_min

    if args.combinar is None:
        args.combinar = "suma" if args.senal == "corriente" else "promedio"
    if args.tolerancia is None:
        args.tolerancia = max(0.02, 0.1 * args.objetivo)
    args.contacto = min(args.contacto, 0.5 * args.objetivo)
    print(f"Señal: {args.senal} | dedos combinados por {args.combinar} | "
          f"objetivo {args.objetivo} ± {args.tolerancia:.3f} | contacto {args.contacto:.3f}")
    if args.objetivo >= args.fuerza_max:
        print("El objetivo debe ser menor que --fuerza-max.")
        return

    perfil = None
    if args.senal == "corriente":
        try:
            perfil = f21.cargar_perfil()
        except FileNotFoundError:
            print("Falta perfil_corriente.csv: corre primero py 22_perfil_corriente.py")
            return
        faltan = [d for d in args.dedos if d not in perfil]
        if faltan:
            print(f"El perfil no incluye: {faltan}. Vuelve a correr el 22 con esos dedos.")
            return

    os.makedirs("resultados", exist_ok=True)
    sello = datetime.now().strftime("%Y%m%d_%H%M%S")
    ruta = os.path.join("resultados", f"fuerza_vision_{sello}.csv")

    # 1) Camara primero (tarda ~2 s en ajustarse)
    print("Prendiendo la camara...")
    vision = Vision(args.camara, args.video, "resultados", sello)
    vision.start()
    vision.listo.wait(15)
    if vision.error or not vision.listo.is_set():
        print(f"Problema con la camara: {vision.error or 'no respondio'}")
        return

    # 2) Mano (igual que el 21)
    from ah_wrapper import AHSerialClient
    client = (AHSerialClient(port=args.puerto, baud_rate=460800) if args.puerto
              else AHSerialClient())

    CANAL, ADELANTO = f21.CANAL, f21.ADELANTO
    home = None
    estado = "sin_iniciar"
    hold, comp_hold, F = [], [], 0.0
    alto_ref = None
    try:
        t0 = time.time()
        while (client.hand.get_position() is None or client.hand.get_fsr() is None) \
                and time.time() - t0 < 5:
            time.sleep(0.1)
        home = list(client.hand.get_position())
        print("HOME:", [round(x, 1) for x in home])
        base = list(home)
        if args.pre:
            base = [home[i] + max(-25, min(args.pre[i], 30)) for i in range(4)]
            base.append(max(0.0, min(100.0, home[4] + args.pre[4])))
            base.append(max(-100.0, min(0.0, home[5] + args.pre[5])))
            print("Preagarre:", [round(x, 1) for x in base])
            client.set_position(base)
            time.sleep(1.5)
        if args.rot_pulgar is not None:
            base[5] = max(-100.0, min(0.0, args.rot_pulgar))
            print(f"Girando el pulgar hacia adentro: rotación {base[5]:.0f}")
            client.set_position(base)
            time.sleep(1.5)

        print("Tara: no toques la mano 1 s...")
        muestras = []
        t0 = time.time()
        while time.time() - t0 < 1.0:
            muestras.append(list(client.hand.get_fsr()))
            time.sleep(0.02)
        tara = [sum(m[k] for m in muestras) / len(muestras) for k in range(30)]

        vision.texto = "Acomoda el Morf y da Enter en la consola"
        input(f"\nAcomoda el Morf (que la camara lo vea completo en el recuadro) "
              f"y presiona Enter para apretar a {args.objetivo} ...")

        # 3) Referencia de la camara: el Morf todavia sin apretar
        alto_ref = vision.fijar_referencia()
        if alto_ref:
            print(f"Referencia del Morf: {alto_ref:.0f} px a lo largo del {vision.eje}")
        else:
            print("OJO: la camara no ve el Morf; la compresion saldra vacia.")
        vision.foto("inicio")

        cab = (["t_s", "estado", "objetivo", "fuerza_filtrada"] +
               [f"F_{d}" for d in args.dedos] + [f"pos_{d}" for d in args.dedos] +
               [f"cmd_{d}" for d in args.dedos] + [f"corriente_{d}" for d in args.dedos] +
               ["alto_px", "ancho_px", "compresion_pct"] + [f"pct_{c}" for c in COLORES])

        def renglon(w, t, est, F, fd, objetivo_pos):
            pos = client.hand.get_position()
            cur = client.hand.get_current() or [0] * 6
            w.writerow([f"{t:.3f}", est, args.objetivo, f"{F:.4f}"] +
                       [f"{v:.4f}" for v in fd] +
                       [f"{pos[CANAL[d]]:.3f}" for d in args.dedos] +
                       [f"{objetivo_pos[CANAL[d]]:.3f}" for d in args.dedos] +
                       [f"{cur[CANAL[d]]:.4f}" for d in args.dedos] +
                       vision.fila())

        objetivo_pos = list(base)
        estado = "acercando"
        t_ini = time.perf_counter()
        t_en_rango = None
        ventana = deque(maxlen=5)
        with open(ruta, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cab)
            while True:
                t = time.perf_counter() - t_ini
                fd = f21.senal_dedos(args, client, tara, home, perfil)
                F_crudo = f21.combinar(fd, args.combinar)
                ventana.append(F_crudo)
                F = sum(ventana) / len(ventana)
                error = args.objetivo - F
                if estado == "acercando" and t > 0.3 and F >= args.contacto:
                    estado = "apretando"
                if F_crudo > args.fuerza_max:
                    estado = "ABORTO_FUERZA"
                elif t > args.timeout:
                    estado = "ABORTO_TIEMPO"
                elif estado == "apretando" and abs(error) <= args.tolerancia:
                    t_en_rango = t_en_rango if t_en_rango is not None else t
                    if t - t_en_rango >= 0.5:
                        estado = "LISTO"
                else:
                    t_en_rango = None
                    if estado == "acercando":
                        paso = args.paso
                    else:
                        paso = max(-args.paso_fino, min(args.paso_fino, args.ganancia * error))
                    real = client.hand.get_position()
                    for d in args.dedos:
                        c = CANAL[d]
                        nuevo = min(objetivo_pos[c] + paso, real[c] + ADELANTO)
                        objetivo_pos[c] = max(base[c], min(nuevo, base[c] + args.max_avance))
                    if error > 0 and all(real[CANAL[d]] >= base[CANAL[d]] + args.max_avance - 1
                                         for d in args.dedos):
                        estado = "ABORTO_RECORRIDO"
                    client.set_position(objetivo_pos)

                renglon(w, t, estado, F, fd, objetivo_pos)
                comp = vision.compresion()
                vision.texto = (f"{estado}  fuerza {F:.2f}{texto_newtons(F)}/{args.objetivo}"
                                + ("" if comp is None else f"  comp {comp:.0f}%"))
                print(f"\r{t:5.1f}s  fuerza {F:6.3f} / objetivo {args.objetivo:.3f}  "
                      + ("" if comp is None else f"compresion {comp:5.1f}%  ")
                      + f"[{estado}]   ", end="", flush=True)
                if estado not in ("acercando", "apretando"):
                    break
                time.sleep(0.05 if estado == "apretando" else 0.02)

            print()
            if estado.startswith("ABORTO"):
                print(f"Detenido: {estado}. Abriendo.")
                vision.foto("aborto")
            else:
                print(f"Objetivo alcanzado: {F:.3f}. Sosteniendo {args.sostener} s...")
                time.sleep(0.2)
                vision.foto("listo")
                t_h = time.perf_counter()
                corrigiendo = False
                while time.perf_counter() - t_h < args.sostener:
                    fd = f21.senal_dedos(args, client, tara, home, perfil)
                    F_crudo = f21.combinar(fd, args.combinar)
                    ventana.append(F_crudo)
                    F = sum(ventana) / len(ventana)
                    hold.append(F)
                    comp = vision.compresion()
                    if comp is not None:
                        comp_hold.append(comp)
                    if F_crudo > args.fuerza_max:
                        print("\nFuerza máxima superada mientras sostenía. Abriendo.")
                        break
                    error = args.objetivo - F
                    if abs(error) > args.tolerancia:
                        corrigiendo = True
                    elif abs(error) < args.tolerancia / 3:
                        corrigiendo = False
                    if not args.sostener_fijo and corrigiendo:
                        paso = max(-args.paso_fino, min(args.paso_fino, args.ganancia * error))
                        real = client.hand.get_position()
                        for d in args.dedos:
                            c = CANAL[d]
                            nuevo = min(objetivo_pos[c] + paso, real[c] + ADELANTO)
                            objetivo_pos[c] = max(base[c], min(nuevo, base[c] + args.max_avance))
                        client.set_position(objetivo_pos)
                    renglon(w, time.perf_counter() - t_ini, "sosteniendo", F, fd, objetivo_pos)
                    vision.texto = (f"sosteniendo  fuerza {F:.2f}/{args.objetivo}"
                                    + ("" if comp is None else f"  comp {comp:.0f}%"))
                    print(f"\r  sosteniendo  fuerza {F:6.3f}"
                          + ("" if comp is None else f"  compresion {comp:5.1f}%") + "   ",
                          end="", flush=True)
                    time.sleep(0.05)
                print()
                vision.foto("final")
                if hold:
                    prom = sum(hold) / len(hold)
                    dentro = sum(abs(v - args.objetivo) <= args.tolerancia for v in hold)
                    print(f"Fuerza mientras sostuvo: promedio {prom:.3f} "
                          f"(mín {min(hold):.3f}, máx {max(hold):.3f}); "
                          f"{100 * dentro / len(hold):.0f} % del tiempo dentro del objetivo"
                          f"{texto_newtons(prom)}")
                if comp_hold:
                    print(f"Compresion del Morf mientras sostuvo: promedio "
                          f"{np.mean(comp_hold):.1f} % (mín {min(comp_hold):.1f}, "
                          f"máx {max(comp_hold):.1f})")

        # 4) Resumen de la corrida (una fila por corrida)
        ruta_res = os.path.join("resultados", "resumen_fuerza_vision.csv")
        nuevo = not os.path.exists(ruta_res)
        pos_fin = client.hand.get_position()
        with open(ruta_res, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if nuevo:
                w.writerow(["fecha", "objetivo", "resultado", "fuerza_prom_sostenida",
                            "compresion_prom_pct", "ref_px", "eje"] +
                           [f"pos_final_{d}" for d in args.dedos] + ["csv", "fuerza_N_estimada"])
            w.writerow([sello, args.objetivo, estado,
                        f"{np.mean(hold):.3f}" if hold else "",
                        f"{np.mean(comp_hold):.1f}" if comp_hold else "",
                        f"{alto_ref:.0f}" if alto_ref else "", vision.eje] +
                       [f"{pos_fin[CANAL[d]]:.2f}" for d in args.dedos] + [ruta,
                        f"{a_newtons(np.mean(hold)):.2f}" if hold and a_newtons(np.mean(hold)) else ""])
        print(f"Resumen agregado a {ruta_res}")
    except KeyboardInterrupt:
        print("\nInterrumpido.")
    finally:
        if home is not None:
            print("Regresando a HOME...")
            client.set_position(home)
            time.sleep(1.0)
        client.close()
        vision.parar.set()
        vision.join(timeout=3)
        print(f"CSV: {ruta}")


if __name__ == "__main__":
    main()
