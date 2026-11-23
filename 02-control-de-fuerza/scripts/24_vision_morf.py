"""
24_vision_morf.py - Mide el Morf con la camara (Logitech C920 u otra webcam).

Que hace:
  - Abre la camara, fija exposicion, balance de blancos y enfoque para que
    las mediciones no cambien solas.
  - Encuentra el Morf (la mancha de colores mas cercana al centro de la imagen).
  - Mide alto, ancho y que porcentaje se ve de cada color.
  - Toma como referencia la altura MAXIMA que ha visto (el Morf sin apretar)
    y de ahi calcula la compresion en %. No importa si lo acomodas despues
    de arrancar.
  - Muestra todo en una ventana y lo guarda en vision/vision_FECHA.csv
    junto con una foto al inicio y otra al final.

Uso normal (camara conectada):
    py 24_vision_morf.py

Para salir: tecla q o Esc en la ventana (o --duracion N segundos).

Opciones utiles:
    --camara 0|1        que camara usar (por defecto prueba la 1 y luego la 0)
    --duracion 30       se cierra sola despues de 30 s
    --imagen foto.jpg   mide una foto en vez de la camara (para probar)
    --video clip.mp4    mide un video en vez de la camara
    --s-min / --v-min   umbrales de color (si no encuentra bien el Morf)
"""
import argparse
import csv
import os
import sys
import time
from datetime import datetime

import cv2
import numpy as np

# Rangos de tono (H en OpenCV va de 0 a 179)
COLORES = {
    "verde":    [(35, 85)],
    "amarillo": [(22, 35)],
    "naranja":  [(8, 22)],
    "rojo":     [(140, 180), (0, 8)],
    "azul":     [(85, 135)],
}
S_MIN, V_MIN = 150, 50     # probado con la C920 en luz de interior
SEG_REFERENCIA = 1.0       # segundos antes de empezar a mostrar compresion


# --------------------------------------------------------------------------
# Deteccion (funcion reutilizable: luego se puede llamar desde el script 21)
# --------------------------------------------------------------------------
def medir(frame):
    """Regresa dict con la medicion del Morf, o None si no lo encuentra."""
    h, w = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    H, S, V = cv2.split(hsv)
    m = ((S > S_MIN) & (V > V_MIN)).astype(np.uint8) * 255
    k = max(3, int(round(w / 320)))              # escala los filtros al tamano
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((4 * k + 1, 4 * k + 1), np.uint8))

    n, lab, st, cen = cv2.connectedComponentsWithStats(m)
    if n <= 1:
        return None
    areas = st[1:, cv2.CC_STAT_AREA]
    amax = areas.max()
    if amax < 0.002 * h * w:                      # nada suficientemente grande
        return None
    # de las manchas grandes, la mas cercana al centro (evita stickers del fondo)
    cand = [i + 1 for i in range(len(areas)) if areas[i] >= 0.3 * amax]
    cx0, cy0 = w / 2, h / 2
    idx = min(cand, key=lambda i: (cen[i][0] - cx0) ** 2 + (cen[i][1] - cy0) ** 2)

    sel = lab == idx
    ys, xs = np.where(sel)
    x0, x1 = np.percentile(xs, [1, 99])
    y0, y1 = np.percentile(ys, [1, 97])          # 97: ignora reflejo de abajo
    alto, ancho = float(y1 - y0), float(x1 - x0)

    hh = H[sel]
    frac = {}
    for nombre, rangos in COLORES.items():
        cuenta = np.zeros(hh.shape, bool)
        for a, b in rangos:
            cuenta |= (hh >= a) & (hh < b)
        frac[nombre] = 100.0 * cuenta.mean()

    return {
        "x0": int(x0), "y0": int(y0), "x1": int(x1), "y1": int(y1),
        "alto_px": alto, "ancho_px": ancho,
        "alto_ancho": alto / ancho if ancho > 0 else 0.0,
        "area_px": int(sel.sum()),
        "frac": frac,
    }


def dibujar(frame, r, compresion, t):
    out = frame.copy()
    if r is None:
        cv2.putText(out, "Morf no encontrado", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 2)
        return out
    cv2.rectangle(out, (r["x0"], r["y0"]), (r["x1"], r["y1"]), (255, 255, 255), 2)
    lineas = [
        f"t={t:5.1f}s  alto={r['alto_px']:.0f}px  ancho={r['ancho_px']:.0f}px",
        "compresion: " + ("midiendo..." if compresion is None
                          else f"{compresion:5.1f}%"),
        "  ".join(f"{k[:3]} {v:.0f}%" for k, v in r["frac"].items()),
    ]
    for i, txt in enumerate(lineas):
        y = 35 + 32 * i
        cv2.putText(out, txt, (15, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4)
        cv2.putText(out, txt, (15, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    return out


# --------------------------------------------------------------------------
# Camara
# --------------------------------------------------------------------------
def abrir_camara(indice):
    backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
    indices = [indice] if indice is not None else [1, 0]
    for i in indices:
        cap = cv2.VideoCapture(i, backend)
        if cap.isOpened():
            ok, _ = cap.read()
            if ok:
                print(f"Usando camara {i}")
                return cap
        cap.release()
    sys.exit("No encontre ninguna camara. Revisa que este conectada.")


def configurar_camara(cap):
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS, 30)
    # Dejar que se ajuste sola un momento...
    cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
    cap.set(cv2.CAP_PROP_AUTO_WB, 1)
    cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)
    t0 = time.time()
    while time.time() - t0 < 2.0:
        cap.read()
    # ...y luego congelar lo que eligio, para que no cambie durante la prueba
    exp = cap.get(cv2.CAP_PROP_EXPOSURE)
    wb = cap.get(cv2.CAP_PROP_WB_TEMPERATURE)
    foco = cap.get(cv2.CAP_PROP_FOCUS)
    cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
    if -13 <= exp <= 0:
        cap.set(cv2.CAP_PROP_EXPOSURE, exp)
    else:
        cap.set(cv2.CAP_PROP_EXPOSURE, -6)
    cap.set(cv2.CAP_PROP_AUTO_WB, 0)
    if 2000 <= wb <= 7500:
        cap.set(cv2.CAP_PROP_WB_TEMPERATURE, wb)
    cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
    if foco >= 0:
        cap.set(cv2.CAP_PROP_FOCUS, foco)
    w = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    h = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    print(f"Resolucion {w:.0f}x{h:.0f}  exposicion={exp}  balance={wb}  foco={foco}")


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camara", type=int, default=None)
    ap.add_argument("--duracion", type=float, default=0, help="0 = hasta presionar q")
    ap.add_argument("--imagen", default=None)
    ap.add_argument("--video", default=None)
    ap.add_argument("--sin-ventana", action="store_true")
    ap.add_argument("--s-min", type=int, default=S_MIN)
    ap.add_argument("--v-min", type=int, default=V_MIN)
    args = ap.parse_args()
    globals()["S_MIN"], globals()["V_MIN"] = args.s_min, args.v_min

    os.makedirs("vision", exist_ok=True)
    sello = datetime.now().strftime("%Y%m%d_%H%M%S")

    # --- Modo foto: medir una imagen y salir
    if args.imagen:
        frame = cv2.imread(args.imagen)
        if frame is None:
            sys.exit(f"No pude abrir {args.imagen}")
        r = medir(frame)
        if r is None:
            print("Morf no encontrado")
        else:
            print(f"alto={r['alto_px']:.0f}px ancho={r['ancho_px']:.0f}px "
                  f"alto/ancho={r['alto_ancho']:.2f}  " +
                  "  ".join(f"{k} {v:.0f}%" for k, v in r["frac"].items()))
        salida = os.path.join("vision", f"medida_{sello}.jpg")
        cv2.imwrite(salida, dibujar(frame, r, None, 0))
        print(f"Guardado {salida}")
        return

    # --- Modo camara o video
    if args.video:
        cap = cv2.VideoCapture(args.video)
        if not cap.isOpened():
            sys.exit(f"No pude abrir {args.video}")
    else:
        cap = abrir_camara(args.camara)
        configurar_camara(cap)

    ruta_csv = os.path.join("vision", f"vision_{sello}.csv")
    f = open(ruta_csv, "w", newline="")
    wr = csv.writer(f)
    wr.writerow(["epoch", "t_s", "encontrado", "alto_px", "ancho_px", "alto_ancho",
                 "compresion_pct"] + [f"pct_{c}" for c in COLORES])

    print("Referencia = la altura maxima que vea del Morf (sin apretar).")
    print("Para salir: q o Esc en la ventana.")
    t0 = time.time()
    alto_ref = None
    hist = []
    ultimo = None
    foto_inicio = False

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        ahora = time.time()
        t = ahora - t0
        r = medir(frame)

        comp = None
        if r is not None:
            hist = (hist + [r["alto_px"]])[-5:]
            alto_suave = float(np.median(hist))
            if len(hist) >= 5 and (alto_ref is None or alto_suave > alto_ref):
                alto_ref = alto_suave
            if alto_ref and t >= SEG_REFERENCIA:
                comp = 100.0 * (1 - alto_suave / alto_ref)
            wr.writerow([f"{ahora:.3f}", f"{t:.3f}", 1, f"{r['alto_px']:.1f}",
                         f"{r['ancho_px']:.1f}", f"{r['alto_ancho']:.3f}",
                         "" if comp is None else f"{comp:.1f}"] +
                        [f"{r['frac'][c]:.1f}" for c in COLORES])
        else:
            wr.writerow([f"{ahora:.3f}", f"{t:.3f}", 0, "", "", "", ""] + [""] * len(COLORES))

        vis = dibujar(frame, r, comp, t)
        ultimo = vis
        if not foto_inicio and t >= SEG_REFERENCIA:
            cv2.imwrite(os.path.join("vision", f"vision_{sello}_inicio.jpg"), vis)
            foto_inicio = True

        if not args.sin_ventana:
            cv2.imshow("Morf (q para salir)", vis)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
        if args.duracion and t >= args.duracion:
            break

    cap.release()
    f.close()
    if ultimo is not None:
        cv2.imwrite(os.path.join("vision", f"vision_{sello}_final.jpg"), ultimo)
    cv2.destroyAllWindows()
    print(f"Guardado {ruta_csv}")


if __name__ == "__main__":
    main()
