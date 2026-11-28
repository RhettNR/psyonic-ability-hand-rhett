"""
21 — Apretar el Morf hasta una fuerza objetivo (control por fuerza, SIN visión).

La mano cierra los dedos elegidos en pasos pequeños, lee los sensores táctiles
de esos dedos y se detiene cuando la fuerza llega al objetivo. Luego la
sostiene unos segundos y regresa a HOME.

Unidades: "unidades del sensor" (lo que entrega get_fsr()). Hasta calibrar,
NO hay que asumir que son Newtons.

Secuencia:
  1. Conecta. La mano debe estar en su postura inicial (HOME), sin tocar nada.
  2. Tara: promedia los sensores 1 s y ese valor pasa a ser el cero.
  3. Te pide colocar el Morf entre los dedos (apenas tocándolos) y Enter.
  4. Fase "acercando": cierra rápido hasta detectar contacto (--contacto).
     Fase "apretando": pasos pequeños proporcionales al error hasta llegar
     al objetivo ± tolerancia (fuerza filtrada con promedio móvil).
  5. Sostiene, imprime el resultado y regresa a HOME.

Seguridad:
  - Cada dedo avanza como máximo --max-avance unidades desde el inicio
    (HOME, o la postura --pre si se usa).
  - Si la fuerza pasa de --fuerza-max, abre de inmediato.
  - Tiempo máximo --timeout.
  - Si el dedo deja de avanzar durante 1 s sin que sus sensores marquen fuerza
    (el Morf lo toca fuera de la yema), se detiene: ABORTO_SIN_SENSOR.
  - Ctrl+C en cualquier momento: regresa a HOME y cierra la conexión.

Uso:
    py 21_apretar_a_fuerza.py --objetivo 1.0
    py 21_apretar_a_fuerza.py --objetivo 1.5 --dedos indice pulgar
    py 21_apretar_a_fuerza.py --objetivo 1.0 --metrica suma --puerto COM3
    py 21_apretar_a_fuerza.py --dedos indice medio anular menique --senal corriente --objetivo 0.2
    py 21_apretar_a_fuerza.py --objetivo 1.0 --pre 0 0 0 0 0 -10   # pulgar girado
    py 21_apretar_a_fuerza.py --dedos indice medio anular menique --senal corriente \
        --objetivo 0.5 --pre 0 0 0 0 20 -40   # pulgar fijo como pared (valores del 23)

Métrica de fuerza por dedo:
  max   (por defecto) = el sensor con mayor lectura del dedo
  suma  = suma solo de los sensores con lectura positiva
Cómo se combinan los dedos (--combinar):
  promedio (por defecto con --senal fsr): en una pinza, pulgar e índice
           reciben más o menos la misma fuerza.
  suma     (por defecto con --senal corriente): fuerza total de los dedos
           contra la palma; es la que realmente recibe el Morf.
  max      = el dedo que más aprieta.
Tolerancia por defecto: 10 % del objetivo (mínimo 0.02).
"""

import argparse
import csv
import os
import time
from collections import deque
from datetime import datetime

DEDOS = ["indice", "medio", "anular", "menique", "pulgar"]
# canal de posición que cierra cada dedo (el pulgar se cierra con la flexión, canal 4)
CANAL = {"indice": 0, "medio": 1, "anular": 2, "menique": 3, "pulgar": 4}
ADELANTO = 3.0  # unidades máximas que el comando va por delante de la posición real


def fuerza_dedo(fsr, tara, dedo, metrica):
    i = DEDOS.index(dedo)
    vals = [fsr[k] - tara[k] for k in range(i * 6, i * 6 + 6)]
    if metrica == "suma":
        return sum(v for v in vals if v > 0)
    return max(0.0, max(vals))


def cargar_perfil(ruta="perfil_corriente.csv"):
    """dedo -> lista ordenada de (avance, corriente en vacío)."""
    perfil = {}
    with open(ruta, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            perfil.setdefault(r["dedo"], []).append((float(r["avance"]),
                                                    float(r["corriente_media"])))
    for d in perfil:
        perfil[d].sort()
    return perfil


def corriente_vacio(perfil, dedo, avance):
    pts = perfil[dedo]
    if avance <= pts[0][0]:
        return pts[0][1]
    if avance >= pts[-1][0]:
        return pts[-1][1]
    for (a0, c0), (a1, c1) in zip(pts, pts[1:]):
        if a0 <= avance <= a1:
            return c0 + (c1 - c0) * (avance - a0) / (a1 - a0 or 1)
    return pts[-1][1]


def combinar(fd, modo):
    if modo == "suma":
        return sum(fd)
    if modo == "max":
        return max(fd)
    return sum(fd) / len(fd)


def senal_dedos(args, client, tara, home, perfil):
    """Fuerza por dedo según la señal elegida."""
    if args.senal == "fsr":
        fsr = client.hand.get_fsr()
        return [fuerza_dedo(fsr, tara, d, args.metrica) for d in args.dedos]
    cur = client.hand.get_current()
    pos = client.hand.get_position()
    out = []
    for d in args.dedos:
        c = CANAL[d]
        extra = cur[c] - corriente_vacio(perfil, d, pos[c] - home[c])
        out.append(max(0.0, extra))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--objetivo", type=float, required=True)
    ap.add_argument("--dedos", nargs="+", default=["indice", "pulgar"], choices=DEDOS)
    ap.add_argument("--metrica", choices=["max", "suma"], default="max")
    ap.add_argument("--senal", choices=["fsr", "corriente"], default="fsr",
                    help="fsr = sensores de la yema; corriente = corriente del motor "
                         "menos el perfil en vacío (requiere correr antes el script 22)")
    ap.add_argument("--combinar", choices=["promedio", "suma", "max"], default=None,
                    help="cómo juntar los dedos (por defecto: promedio con fsr, "
                         "suma con corriente)")
    ap.add_argument("--tolerancia", type=float, default=None,
                    help="por defecto 10%% del objetivo (mínimo 0.02)")
    ap.add_argument("--paso", type=float, default=0.5,
                    help="avance por ciclo mientras se acerca (sin contacto)")
    ap.add_argument("--paso-fino", type=float, default=0.15,
                    help="avance máximo por ciclo ya en contacto")
    ap.add_argument("--ganancia", type=float, default=0.5,
                    help="unidades de posición por unidad de error de fuerza (en contacto)")
    ap.add_argument("--contacto", type=float, default=0.2,
                    help="fuerza filtrada a partir de la cual se considera contacto")
    ap.add_argument("--max-avance", type=float, default=50.0)
    ap.add_argument("--fuerza-max", type=float, default=6.0)
    ap.add_argument("--timeout", type=float, default=25.0)
    ap.add_argument("--sostener", type=float, default=3.0)
    ap.add_argument("--sostener-fijo", action="store_true",
                    help="sostener solo la posición, sin seguir corrigiendo la fuerza "
                         "(comportamiento anterior)")
    ap.add_argument("--puerto", default=None)
    ap.add_argument("--pre", type=float, nargs=6, default=None,
                    metavar=("IND", "MED", "ANU", "MEN", "P_FLEX", "P_ROT"),
                    help="postura de preagarre: desplazamientos desde HOME "
                         "antes de la tara (p. ej. para girar el pulgar hacia el índice)")
    ap.add_argument("--rot-pulgar", type=float, default=None,
                    help="rotación absoluta del pulgar antes de cerrar (0..-100). "
                         "Más negativo = el pulgar gira hacia adentro de la palma, "
                         "hacia el meñique. Ej.: -75")
    args = ap.parse_args()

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
            perfil = cargar_perfil()
        except FileNotFoundError:
            print("Falta perfil_corriente.csv: corre primero py 22_perfil_corriente.py")
            return
        faltan = [d for d in args.dedos if d not in perfil]
        if faltan:
            print(f"El perfil no incluye: {faltan}. Vuelve a correr el 22 con esos dedos.")
            return

    from ah_wrapper import AHSerialClient
    client = (AHSerialClient(port=args.puerto, baud_rate=460800) if args.puerto
              else AHSerialClient())

    os.makedirs("resultados", exist_ok=True)
    ruta = os.path.join("resultados", f"apretar_{datetime.now():%Y%m%d_%H%M%S}.csv")
    home = None
    try:
        # Esperar datos
        t0 = time.time()
        while (client.hand.get_position() is None or client.hand.get_fsr() is None) \
                and time.time() - t0 < 5:
            time.sleep(0.1)
        home = list(client.hand.get_position())
        print("HOME:", [round(x, 1) for x in home])
        base = list(home)
        if args.pre:
            # dedos: desplazamiento acotado; pulgar: dentro del rango del fabricante
            # (flexión 0..100, rotación 0..-100), para poder usarlo como pared fija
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

        # Tara
        print("Tara: no toques la mano 1 s...")
        muestras = []
        t0 = time.time()
        while time.time() - t0 < 1.0:
            muestras.append(list(client.hand.get_fsr()))
            time.sleep(0.02)
        tara = [sum(m[k] for m in muestras) / len(muestras) for k in range(30)]

        if args.pre and "pulgar" not in args.dedos:
            input(f"\nColoca el Morf en la palma, atrapado por el pulgar (el pulgar se "
                  f"queda fijo), y presiona Enter para apretar a {args.objetivo} ...")
        else:
            input(f"\nColoca el Morf entre {' y '.join(args.dedos)} (apenas tocando) "
                  f"y presiona Enter para apretar a {args.objetivo} ...")

        objetivo_pos = list(base)
        estado = "acercando"
        t_ini = time.perf_counter()
        t_en_rango = None
        ventana = deque(maxlen=5)   # promedio móvil de ~0.25 s
        hist_pos = deque()          # (t, posiciones reales) del último segundo
        with open(ruta, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["t_s", "estado", "objetivo", "fuerza_filtrada"] +
                       [f"F_{d}" for d in args.dedos] +
                       [f"pos_{d}" for d in args.dedos] +
                       [f"cmd_{d}" for d in args.dedos] +
                       [f"corriente_{d}" for d in args.dedos])
            while True:
                t = time.perf_counter() - t_ini
                fd = senal_dedos(args, client, tara, home, perfil)
                F_crudo = combinar(fd, args.combinar)
                ventana.append(F_crudo)
                F = sum(ventana) / len(ventana)      # fuerza filtrada
                error = args.objetivo - F
                # los primeros 0.3 s el motor da un pico de corriente al arrancar:
                # no se cuenta como contacto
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
                        paso = args.paso          # sin contacto: avance rápido
                    else:
                        # en contacto: paso proporcional al error, pequeño y acotado
                        paso = max(-args.paso_fino,
                                   min(args.paso_fino, args.ganancia * error))
                    real = client.hand.get_position()
                    for d in args.dedos:
                        c = CANAL[d]
                        nuevo = objetivo_pos[c] + paso
                        # el comando nunca se adelanta más de ADELANTO a la posición
                        # real: evita que, contra el Morf, el motor acumule un
                        # objetivo muy cerrado y dé un apretón brusco
                        nuevo = min(nuevo, real[c] + ADELANTO)
                        objetivo_pos[c] = max(base[c], min(nuevo, base[c] + args.max_avance))
                    if error > 0 and all(real[CANAL[d]] >= base[CANAL[d]] + args.max_avance - 1
                                         for d in args.dedos):
                        estado = "ABORTO_RECORRIDO"
                    # Dedo bloqueado: se le pide cerrar pero su posición REAL no avanzó
                    # en el último segundo, y los sensores no marcan fuerza -> el Morf
                    # toca el dedo fuera de la yema (sin sensores).
                    hist_pos.append((t, [real[CANAL[d]] for d in args.dedos]))
                    while hist_pos and t - hist_pos[0][0] > 1.0:
                        hist_pos.popleft()
                    if (args.senal == "fsr" and estado == "acercando" and t > 1.0
                            and F < args.contacto
                            and t - hist_pos[0][0] > 0.9
                            and all(abs(real[CANAL[d]] - p0) < 0.5
                                    for d, p0 in zip(args.dedos, hist_pos[0][1]))):
                        estado = "ABORTO_SIN_SENSOR"
                    client.set_position(objetivo_pos)

                pos = client.hand.get_position()
                w.writerow([f"{t:.3f}", estado, args.objetivo, f"{F:.4f}"] +
                           [f"{v:.4f}" for v in fd] +
                           [f"{pos[CANAL[d]]:.3f}" for d in args.dedos] +
                           [f"{objetivo_pos[CANAL[d]]:.3f}" for d in args.dedos] +
                           [f"{(client.hand.get_current() or [0]*6)[CANAL[d]]:.4f}"
                            for d in args.dedos])
                print(f"\r{t:5.1f}s  fuerza {F:6.3f} / objetivo {args.objetivo:.3f}  "
                      + "  ".join(f"{d}={v:.3f}" for d, v in zip(args.dedos, fd))
                      + f"  [{estado}]   ", end="", flush=True)

                if estado not in ("acercando", "apretando"):
                    break
                time.sleep(0.05 if estado == "apretando" else 0.02)

            print()
            if estado == "ABORTO_SIN_SENSOR":
                print("Detenido: el dedo está bloqueado por el Morf pero sus sensores "
                      "no marcan fuerza.\nEl contacto quedó fuera de la yema "
                      "(falange media, costado o punta). Reacomoda el Morf. Abriendo.")
            elif estado.startswith("ABORTO"):
                print(f"Detenido: {estado}. Abriendo.")
            else:
                print(f"Objetivo alcanzado: {F:.3f} (objetivo {args.objetivo}). "
                      f"Sosteniendo {args.sostener} s...")
                # Sostener CORRIGIENDO: el Morf es blando y se acomoda, así que la
                # fuerza baja si solo se mantiene la posición. Se sigue el mismo
                # control (pasos proporcionales al error, en ambos sentidos) con una
                # zona muerta igual a la tolerancia para no estar moviéndose siempre.
                t_h = time.perf_counter()
                hold = []
                corrigiendo = False
                while time.perf_counter() - t_h < args.sostener:
                    fd = senal_dedos(args, client, tara, home, perfil)
                    F_crudo = combinar(fd, args.combinar)
                    ventana.append(F_crudo)
                    F = sum(ventana) / len(ventana)
                    hold.append(F)
                    if F_crudo > args.fuerza_max:
                        print("\nFuerza máxima superada mientras sostenía. Abriendo.")
                        break
                    error = args.objetivo - F
                    # histéresis: empieza a corregir al salir de la tolerancia y sigue
                    # hasta volver cerca del objetivo (un tercio de la tolerancia)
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
                    pos = client.hand.get_position()
                    w.writerow([f"{time.perf_counter() - t_ini:.3f}", "sosteniendo",
                                args.objetivo, f"{F:.4f}"] + [f"{v:.4f}" for v in fd] +
                               [f"{pos[CANAL[d]]:.3f}" for d in args.dedos] +
                               [f"{objetivo_pos[CANAL[d]]:.3f}" for d in args.dedos] +
                               [f"{(client.hand.get_current() or [0]*6)[CANAL[d]]:.4f}"
                                for d in args.dedos])
                    print(f"\r  sosteniendo  fuerza {F:6.3f} / objetivo {args.objetivo:.3f}   ",
                          end="", flush=True)
                    time.sleep(0.05)
                print()
                prom = sum(hold) / max(1, len(hold))
                if hold:
                    dentro = sum(abs(v - args.objetivo) <= args.tolerancia for v in hold)
                    print(f"Fuerza (filtrada) mientras sostuvo: promedio {prom:.3f} "
                          f"(mín {min(hold):.3f}, máx {max(hold):.3f}); "
                          f"{100 * dentro / len(hold):.0f} % del tiempo dentro de "
                          f"{args.objetivo} ± {args.tolerancia:.3f}")
    except KeyboardInterrupt:
        print("\nInterrumpido.")
    finally:
        if home is not None:
            print("Regresando a HOME...")
            client.set_position(home)
            time.sleep(1.0)
        client.close()
        print(f"CSV: {ruta}")


if __name__ == "__main__":
    main()
