"""
20 — Lectura de los sensores de fuerza (FSR) de la Ability Hand.

NO mueve la mano: solo lee. Sirve para saber, antes de programar el control:
  - qué dedos y qué sensores responden al apretar el Morf,
  - en qué rango se mueven los valores (la librería los convierte con una
    curva de fábrica; hay que confirmar si equivalen a Newtons),
  - cuánto ruido tienen en reposo.

La mano tiene 30 sensores táctiles: 6 por dedo, en este orden:
  índice, medio, anular, meñique, pulgar.

Uso:
    py 20_leer_fuerza.py                 # detecta el puerto solo
    py 20_leer_fuerza.py --puerto COM3   # puerto explícito
    py 20_leer_fuerza.py --segundos 60

Prueba sugerida (con la mano quieta y abierta):
  1. 5 s sin tocar nada (ruido en reposo).
  2. Presiona el Morf contra la yema del índice, suave y luego más fuerte.
  3. Repite con el pulgar y con el medio.
Ctrl+C termina. Los datos quedan en resultados/fsr_<fecha>.csv
"""

import argparse
import csv
import os
import time
from datetime import datetime

DEDOS = ["indice", "medio", "anular", "menique", "pulgar"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puerto", default=None)
    ap.add_argument("--segundos", type=float, default=45)
    ap.add_argument("--hz", type=float, default=20)
    args = ap.parse_args()

    from ah_wrapper import AHSerialClient

    if args.puerto:
        client = AHSerialClient(port=args.puerto, baud_rate=460800)
    else:
        client = AHSerialClient()

    os.makedirs("resultados", exist_ok=True)
    ruta = os.path.join("resultados", f"fsr_{datetime.now():%Y%m%d_%H%M%S}.csv")
    campos = ["t_s"] + [f"{d}_{k}" for d in DEDOS for k in range(1, 7)] + \
             [f"{d}_suma" for d in DEDOS]

    try:
        # Esperar el primer paquete con datos táctiles
        fsr, t0 = None, time.time()
        while fsr is None and time.time() - t0 < 5:
            time.sleep(0.1)
            fsr = client.hand.get_fsr()
        if fsr is None:
            print("La mano no mandó datos táctiles en 5 s. ¿Está encendida?")
            return

        print("Leyendo sensores. Suma por dedo (máximo de un sensor entre paréntesis).")
        print("Ctrl+C para terminar.\n")
        print("   t   " + "".join(f"{d:>16}" for d in DEDOS))

        with open(ruta, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(campos)
            t_ini = time.perf_counter()
            maximos = [0.0] * 5
            while True:
                t = time.perf_counter() - t_ini
                if t > args.segundos:
                    break
                fsr = client.hand.get_fsr() or [0.0] * 30
                sumas = [sum(fsr[i * 6:(i + 1) * 6]) for i in range(5)]
                picos = [max(fsr[i * 6:(i + 1) * 6]) for i in range(5)]
                maximos = [max(a, b) for a, b in zip(maximos, sumas)]
                w.writerow([f"{t:.3f}"] + [f"{v:.4f}" for v in fsr] +
                           [f"{s:.4f}" for s in sumas])
                print(f"\r{t:6.1f} " + "".join(
                    f"{s:9.3f} ({p:5.2f})" for s, p in zip(sumas, picos)),
                    end="", flush=True)
                time.sleep(1 / args.hz)
    except KeyboardInterrupt:
        pass
    finally:
        client.close()
        print("\n\nSuma máxima por dedo durante la prueba:")
        try:
            for d, m in zip(DEDOS, maximos):
                print(f"  {d:8} {m:.3f}")
        except NameError:
            pass
        print(f"\nCSV: {ruta}")


if __name__ == "__main__":
    main()
