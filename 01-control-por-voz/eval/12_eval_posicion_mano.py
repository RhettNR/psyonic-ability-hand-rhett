"""
12 — Evaluación en la mano física: precisión, repetibilidad, tiempo de
asentamiento, STOP y límites de seguridad.

NECESITA la PSYONIC Ability Hand conectada (COM3). No usa el LLM.
Usa SOLO los gestos ya probados físicamente (GESTURE_OFFSETS de 07) y los
mismos límites seguros (SAFE_OFFSET_LIMITS).

Pruebas:
  A) Gestos: para cada gesto, N veces: HOME -> gesto. Muestrea la posición
     cada 50 ms durante 3 s y registra error por canal a 1.2 s (el
     SETTLE_TIME de 07) y a 3 s, y el tiempo en que todos los canales
     quedan dentro de ±3 (tolerancia de 07).
  B) STOP: inicia PUÑO, a los 0.25 s manda STOP (retener posición actual,
     como stop_hand() de 07) y mide cuánto se sigue moviendo después.
  C) Límites: comprueba sin mover la mano que objetivos exagerados quedan
     recortados a los límites seguros.

Salida: resultados/posicion_<fecha>.csv, resultados/stop_<fecha>.csv

Uso:
    python 12_eval_posicion_mano.py               # N = 10 por gesto
    python 12_eval_posicion_mano.py --n 5 --sin-stop
Ctrl+C en cualquier momento: la mano regresa a HOME y se cierra la conexión.
"""

import argparse
import time

from eval_comun import (
    CANALES, GESTURE_OFFSETS, POSITION_TOLERANCE, SAFE_OFFSET_LIMITS,
    SETTLE_TIME, EscritorCSV,
    clamp_target, ruta_csv,
)

MUESTREO_S = 0.05
VENTANA_S = 3.0


def leer(client):
    return list(client.hand.get_position())


def leer_corriente(client):
    try:
        return list(client.hand.get_current())
    except Exception:
        return [float("nan")] * 6


def mover_y_muestrear(client, target):
    """Manda target y muestrea VENTANA_S. Devuelve lista de (t, pos, corr)."""
    muestras = []
    t0 = time.perf_counter()
    client.set_position(target)
    while True:
        t = time.perf_counter() - t0
        muestras.append((t, leer(client), leer_corriente(client)))
        if t >= VENTANA_S:
            break
        time.sleep(MUESTREO_S)
    return muestras


def errores(target, pos):
    return [abs(target[i] - pos[i]) for i in range(6)]


def prueba_gestos(client, home, n, out):
    for gesto, offsets in GESTURE_OFFSETS.items():
        raw = [home[i] + offsets[i] for i in range(6)]
        target, _ = clamp_target(raw, home)
        for rep in range(1, n + 1):
            client.set_position(home)
            time.sleep(1.5)
            muestras = mover_y_muestrear(client, target)

            # error a SETTLE_TIME (primer muestreo >= 1.2 s) y al final
            m12 = next(m for m in muestras if m[0] >= SETTLE_TIME)
            mfin = muestras[-1]
            e12, efin = errores(target, m12[1]), errores(target, mfin[1])

            t_asent = ""
            for t, pos, _ in muestras:
                if max(errores(target, pos)) <= POSITION_TOLERANCE:
                    t_asent = f"{t:.3f}"
                    break

            corr_max = [max(abs(m[2][i]) for m in muestras) for i in range(6)]

            fila = dict(gesto=gesto, repeticion=rep, tiempo_asentamiento_s=t_asent,
                        error_max_1_2s=f"{max(e12):.3f}",
                        error_medio_1_2s=f"{sum(e12) / 6:.3f}",
                        error_max_3s=f"{max(efin):.3f}",
                        dentro_tolerancia_1_2s=int(max(e12) <= POSITION_TOLERANCE))
            for i, c in enumerate(CANALES):
                fila[f"objetivo_{c}"] = f"{target[i]:.3f}"
                fila[f"real_1_2s_{c}"] = f"{m12[1][i]:.3f}"
                fila[f"error_1_2s_{c}"] = f"{e12[i]:.3f}"
                fila[f"corriente_max_{c}"] = f"{corr_max[i]:.3f}"
            out.fila(**fila)
            print(f"{gesto:12} rep {rep:2d} | err máx 1.2 s = {max(e12):6.2f} | "
                  f"err máx 3 s = {max(efin):6.2f} | asentamiento = {t_asent or '>3 s'}")
    client.set_position(home)
    time.sleep(1.5)


def prueba_stop(client, home, n, out):
    offsets = GESTURE_OFFSETS["PUNO"]
    target, _ = clamp_target([home[i] + offsets[i] for i in range(6)], home)
    for rep in range(1, n + 1):
        client.set_position(home)
        time.sleep(1.5)
        client.set_position(target)
        time.sleep(0.25)
        t0 = time.perf_counter()
        retenida = leer(client)
        client.set_position(retenida)           # STOP = retener posición actual
        lat_stop = time.perf_counter() - t0
        time.sleep(1.0)
        despues = leer(client)
        deriva = [abs(despues[i] - retenida[i]) for i in range(6)]
        avance = [abs(retenida[i] - home[i]) / max(abs(target[i] - home[i]), 1e-9)
                  for i in range(6)]
        out.fila(repeticion=rep, latencia_comando_stop_s=f"{lat_stop:.4f}",
                 deriva_max_1s=f"{max(deriva):.3f}",
                 deriva_media_1s=f"{sum(deriva) / 6:.3f}",
                 avance_medio_al_stop=f"{sum(avance) / 6:.3f}")
        print(f"STOP rep {rep:2d} | deriva máx tras 1 s = {max(deriva):.2f} | "
              f"avance del gesto al STOP = {100 * sum(avance) / 6:.0f} %")
    client.set_position(home)
    time.sleep(1.5)


def prueba_limites(home):
    exagerado = [home[i] + d for i, d in enumerate([+80, -80, +80, -80, +80, -80])]
    seguro, recortado = clamp_target(exagerado, home)
    ok = recortado and all(
        lo - 1e-9 <= seguro[i] - home[i] <= hi + 1e-9
        for i, (lo, hi) in enumerate(SAFE_OFFSET_LIMITS))
    print(f"\nLímites: objetivo exagerado recortado = {recortado}; "
          f"todos los canales dentro de límites = {ok}")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10, help="repeticiones por gesto")
    ap.add_argument("--n-stop", type=int, default=5)
    ap.add_argument("--sin-stop", action="store_true")
    args = ap.parse_args()

    from ah_wrapper import AHSerialClient

    print("Conectando con PSYONIC Ability Hand...")
    client = AHSerialClient()
    time.sleep(2)
    home = leer(client)
    print("HOME:", [round(x, 2) for x in home])

    prueba_limites(home)

    campos = ["gesto", "repeticion", "tiempo_asentamiento_s", "error_max_1_2s",
              "error_medio_1_2s", "error_max_3s", "dentro_tolerancia_1_2s"]
    for c in CANALES:
        campos += [f"objetivo_{c}", f"real_1_2s_{c}", f"error_1_2s_{c}",
                   f"corriente_max_{c}"]
    out_pos = EscritorCSV(ruta_csv("posicion"), campos)
    out_stop = None
    try:
        print("\n--- A) Gestos ---")
        prueba_gestos(client, home, args.n, out_pos)
        if not args.sin_stop:
            out_stop = EscritorCSV(ruta_csv("stop"), [
                "repeticion", "latencia_comando_stop_s", "deriva_max_1s",
                "deriva_media_1s", "avance_medio_al_stop"])
            print("\n--- B) STOP ---")
            prueba_stop(client, home, args.n_stop, out_stop)
    except KeyboardInterrupt:
        print("\nInterrumpido por el usuario.")
    finally:
        out_pos.cerrar()
        if out_stop:
            out_stop.cerrar()
        print("Regresando a HOME...")
        client.set_position(home)
        time.sleep(1.0)
        client.close()
        print(f"Conexión cerrada. CSV: {out_pos.ruta}" +
              (f" y {out_stop.ruta}" if out_stop else ""))


if __name__ == "__main__":
    main()
