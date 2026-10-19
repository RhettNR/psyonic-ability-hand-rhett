"""
11 — Evaluación de la interpretación: LLM frente a palabras clave.

NO necesita la mano. Solo OPENAI_API_KEY.

Corre el conjunto de prueba de eval_comun.py (50 instrucciones etiquetadas)
contra:
  - la línea base de palabras clave de 05_demo_real_hand.py
  - la línea base de demo_hackathon.py
  - el LLM con el mismo prompt de 06/07 (REPETICIONES veces cada instrucción,
    para medir consistencia y latencia)

Salida: resultados/llm_vs_kw_<fecha>.csv y un resumen en pantalla.

Uso:
    python 11_eval_llm_vs_palabras_clave.py
    python 11_eval_llm_vs_palabras_clave.py --repeticiones 5 --modelo gpt-5.6-luna
    python 11_eval_llm_vs_palabras_clave.py --sin-llm      # solo líneas base
"""

import argparse
import time
from collections import defaultdict

from eval_comun import (
    CONJUNTO_PRUEBA, MODEL, EscritorCSV, interpretar_llm,
    interpretar_palabras_clave_05, interpretar_palabras_clave_hackathon,
    ruta_csv,
)

CAMPOS = ["instruccion", "esperada", "categoria", "metodo", "repeticion",
          "predicha", "correcta", "latencia_s", "salida_cruda"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeticiones", type=int, default=3)
    ap.add_argument("--modelo", default=MODEL)
    ap.add_argument("--sin-llm", action="store_true")
    args = ap.parse_args()

    ruta = ruta_csv("llm_vs_kw")
    out = EscritorCSV(ruta, CAMPOS)
    aciertos = defaultdict(lambda: [0, 0])  # metodo -> [ok, total]

    def registrar(instr, esp, cat, metodo, rep, pred, lat, raw=""):
        ok = int(pred == esp)
        aciertos[metodo][0] += ok
        aciertos[metodo][1] += 1
        out.fila(instruccion=instr, esperada=esp, categoria=cat, metodo=metodo,
                 repeticion=rep, predicha=pred, correcta=ok,
                 latencia_s=f"{lat:.4f}", salida_cruda=raw.replace("\n", " | "))
        return ok

    print(f"Instrucciones: {len(CONJUNTO_PRUEBA)} | modelo: {args.modelo} | "
          f"repeticiones LLM: {0 if args.sin_llm else args.repeticiones}\n")

    for n, (instr, esp, cat) in enumerate(CONJUNTO_PRUEBA, 1):
        t0 = time.perf_counter()
        p05 = interpretar_palabras_clave_05(instr)
        registrar(instr, esp, cat, "palabras_clave_05", 1, p05, time.perf_counter() - t0)

        t0 = time.perf_counter()
        phk = interpretar_palabras_clave_hackathon(instr)
        registrar(instr, esp, cat, "palabras_clave_hackathon", 1, phk, time.perf_counter() - t0)

        linea = f"[{n:02d}] {instr!r:55} esperada={esp:12} kw05={p05:12} hack={phk:12}"

        if not args.sin_llm:
            preds = []
            for rep in range(1, args.repeticiones + 1):
                try:
                    pred, raw, lat = interpretar_llm(instr, model=args.modelo)
                except Exception as exc:  # error de red/API: se registra y sigue
                    pred, raw, lat = "ERROR", str(exc), 0.0
                registrar(instr, esp, cat, "llm", rep, pred, lat, raw)
                preds.append(pred)
            linea += f" llm={','.join(preds)}"
        print(linea)

    out.cerrar()
    print("\nPrecisión global:")
    for metodo, (ok, tot) in aciertos.items():
        print(f"  {metodo:26} {ok}/{tot} = {100 * ok / tot:.1f} %")
    print(f"\nCSV guardado en: {ruta}")


if __name__ == "__main__":
    main()
