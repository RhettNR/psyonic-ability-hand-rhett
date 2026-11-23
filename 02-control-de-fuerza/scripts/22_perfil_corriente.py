"""
22 — Perfil de corriente en vacío (SIN el Morf).

Los motores consumen algo de corriente solo por cerrar los dedos (resortes,
tendones, fricción), aunque no toquen nada. Para usar la corriente como
medida de fuerza hay que restar ese consumo "en vacío".

Este script cierra los dedos elegidos lentamente desde HOME hasta
--max-avance, los vuelve a abrir, repite --ciclos veces y guarda la
corriente promedio de cada dedo AL CERRAR, en función de su posición:
    perfil_corriente.csv
El script 21 lo usa con --senal corriente.

IMPORTANTE: córrelo con la mano libre, sin el Morf ni nada cerca de los dedos.

Uso:
    py 22_perfil_corriente.py                                    # índice, medio, anular, meñique
    py 22_perfil_corriente.py --dedos indice medio --max-avance 50
"""

import argparse
import csv
import time
from collections import defaultdict

DEDOS = ["indice", "medio", "anular", "menique", "pulgar"]
CANAL = {"indice": 0, "medio": 1, "anular": 2, "menique": 3, "pulgar": 4}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dedos", nargs="+", default=["indice", "medio", "anular", "menique"],
                    choices=DEDOS)
    ap.add_argument("--max-avance", type=float, default=50.0)
    ap.add_argument("--velocidad", type=float, default=10.0, help="unidades por segundo")
    ap.add_argument("--ciclos", type=int, default=2)
    ap.add_argument("--puerto", default=None)
    ap.add_argument("--rot-pulgar", type=float, default=None,
                    help="rotación absoluta del pulgar durante la medición (usa la "
                         "misma que en el 21)")
    args = ap.parse_args()

    from ah_wrapper import AHSerialClient
    client = (AHSerialClient(port=args.puerto, baud_rate=460800) if args.puerto
              else AHSerialClient())
    home = None
    datos = defaultdict(lambda: defaultdict(list))  # dedo -> bin de avance -> corrientes
    try:
        t0 = time.time()
        while client.hand.get_position() is None and time.time() - t0 < 5:
            time.sleep(0.1)
        home = list(client.hand.get_position())
        print("HOME:", [round(x, 1) for x in home])
        rot = home[5]
        if args.rot_pulgar is not None:
            rot = max(-100.0, min(0.0, args.rot_pulgar))
        input("Confirma que NO hay nada cerca de los dedos y presiona Enter...")

        # Los dedos y el pulgar se miden en pasadas SEPARADAS para que no choquen:
        #  - dedos: el pulgar se queda en HOME (sin girar), fuera de su camino
        #  - pulgar: girado a --rot-pulgar, con los dedos abiertos en HOME
        dedos = [d for d in args.dedos if d != "pulgar"]
        pasadas = []
        if dedos:
            pasadas.append(("dedos", dedos, home[5]))
        if "pulgar" in args.dedos:
            pasadas.append(("pulgar", ["pulgar"], rot))

        dt = 0.02
        for nombre, grupo, rot_pasada in pasadas:
            inicio = list(home)
            inicio[5] = rot_pasada
            client.set_position(inicio)
            time.sleep(1.5)
            print(f"\nPasada {nombre}: {', '.join(grupo)} (rotación del pulgar {rot_pasada:.0f})")
            for ciclo in range(args.ciclos):
                for ida in (True, False):
                    n = int(args.max_avance / (args.velocidad * dt))
                    for k in range(n + 1):
                        a = args.max_avance * (k / n if ida else 1 - k / n)
                        obj = list(inicio)
                        for d in grupo:
                            obj[CANAL[d]] = home[CANAL[d]] + a
                        client.set_position(obj)
                        time.sleep(dt)
                        pos = client.hand.get_position()
                        cur = client.hand.get_current()
                        if not ida:
                            continue   # solo se guarda al CERRAR: al abrir la corriente
                                       # cambia de signo y bajaría el promedio
                        for d in grupo:
                            c = CANAL[d]
                            avance_real = pos[c] - home[c]
                            datos[d][round(avance_real)].append(cur[c])
                    print(f"  ciclo {ciclo + 1}: {'cerrando' if ida else 'abriendo'} listo")
                    time.sleep(0.5)
            client.set_position(list(home))
            time.sleep(1.5)

        with open("perfil_corriente.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["dedo", "avance", "corriente_media", "n"])
            for d in args.dedos:
                for b in sorted(datos[d]):
                    v = datos[d][b]
                    w.writerow([d, b, f"{sum(v) / len(v):.4f}", len(v)])
        print("\nCorriente en vacío (media) por dedo, cada 10 unidades de avance:")
        for d in args.dedos:
            fila = []
            for b in range(0, int(args.max_avance) + 1, 10):
                v = datos[d].get(b)
                fila.append(f"{b}:{sum(v) / len(v):.3f}" if v else f"{b}:—")
            print(f"  {d:8} " + "  ".join(fila))
        print("\nGuardado: perfil_corriente.csv")
    except KeyboardInterrupt:
        print("\nInterrumpido.")
    finally:
        if home is not None:
            client.set_position(home)
            time.sleep(1.0)
        client.close()


if __name__ == "__main__":
    main()
