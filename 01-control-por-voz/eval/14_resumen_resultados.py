"""
14 — Resume todos los CSV de la carpeta resultados/ en tablas listas para
el reporte (también las guarda en resultados/resumen.md).

Uso:
    python 14_resumen_resultados.py
"""

import csv
import glob
import os
import statistics as st
from collections import defaultdict

from eval_comun import carpeta_resultados

D = carpeta_resultados()
lineas = []


def p(s=""):
    print(s)
    lineas.append(s)


def leer(patron):
    filas = []
    for ruta in sorted(glob.glob(os.path.join(D, patron))):
        with open(ruta, encoding="utf-8") as f:
            filas += list(csv.DictReader(f))
    return filas


def pct(a, b):
    return f"{100 * a / b:.1f} %" if b else "—"


def mediana(xs):
    xs = [x for x in xs if x is not None]
    return f"{st.median(xs):.2f}" if xs else "—"


def p95(xs):
    xs = sorted(x for x in xs if x is not None)
    return f"{xs[min(len(xs) - 1, int(0.95 * len(xs)))]:.2f}" if xs else "—"


# ---------------- 11: LLM vs palabras clave ----------------
f11 = leer("llm_vs_kw_*.csv")
if f11:
    p("## Interpretación: LLM frente a palabras clave\n")
    p("| Método | Aciertos | Precisión | Falsos movimientos* | Latencia mediana (s) | p95 (s) |")
    p("| --- | --- | --- | --- | --- | --- |")
    por = defaultdict(list)
    for r in f11:
        por[r["metodo"]].append(r)
    for m, rs in por.items():
        ok = sum(int(r["correcta"]) for r in rs)
        inval = [r for r in rs if r["esperada"] == "NO_VALIDO"]
        fm = sum(1 for r in inval if r["predicha"] not in ("NO_VALIDO", "ERROR"))
        lat = [float(r["latencia_s"]) for r in rs if r["predicha"] != "ERROR"]
        p(f"| {m} | {ok}/{len(rs)} | {pct(ok, len(rs))} | {fm}/{len(inval)} | "
          f"{mediana(lat)} | {p95(lat)} |")
    p("\n*Instrucciones inválidas que habrían movido la mano.\n")

    p("### Precisión por categoría\n")
    cats = sorted({r["categoria"] for r in f11})
    p("| Método | " + " | ".join(cats) + " |")
    p("| --- |" + " --- |" * len(cats))
    for m, rs in por.items():
        celdas = []
        for c in cats:
            sub = [r for r in rs if r["categoria"] == c]
            celdas.append(pct(sum(int(r["correcta"]) for r in sub), len(sub)))
        p(f"| {m} | " + " | ".join(celdas) + " |")

    llm = por.get("llm", [])
    if llm:
        grupos = defaultdict(set)
        for r in llm:
            grupos[r["instruccion"]].add(r["predicha"])
        consist = sum(1 for v in grupos.values() if len(v) == 1)
        p(f"\nConsistencia del LLM (misma etiqueta en todas las repeticiones): "
          f"{consist}/{len(grupos)} = {pct(consist, len(grupos))}")
        errores = sorted({(r["instruccion"], r["esperada"], r["predicha"])
                          for r in llm if r["correcta"] == "0"})
        if errores:
            p("\nErrores del LLM:\n")
            p("| Instrucción | Esperada | Predicha |")
            p("| --- | --- | --- |")
            for e in errores:
                p(f"| {e[0]} | {e[1]} | {e[2]} |")
    p()

# ---------------- 12: posición ----------------
f12 = leer("posicion_*.csv")
if f12:
    p("## Mano física: precisión y repetibilidad\n")
    p("| Gesto | N | Dentro de ±3 a 1.2 s | Error máx. mediano 1.2 s | "
      "Error máx. mediano 3 s | Asentamiento mediano (s) |")
    p("| --- | --- | --- | --- | --- | --- |")
    por = defaultdict(list)
    for r in f12:
        por[r["gesto"]].append(r)
    for g, rs in por.items():
        dentro = sum(int(r["dentro_tolerancia_1_2s"]) for r in rs)
        e12 = [float(r["error_max_1_2s"]) for r in rs]
        e3 = [float(r["error_max_3s"]) for r in rs]
        ta = [float(r["tiempo_asentamiento_s"]) for r in rs if r["tiempo_asentamiento_s"]]
        p(f"| {g} | {len(rs)} | {pct(dentro, len(rs))} | {mediana(e12)} | "
          f"{mediana(e3)} | {mediana(ta)} ({len(ta)}/{len(rs)} se asentaron) |")
    canales = [k.replace("error_1_2s_", "") for k in f12[0] if k.startswith("error_1_2s_")]
    p("\nError mediano por canal a 1.2 s:\n")
    p("| Gesto | " + " | ".join(canales) + " |")
    p("| --- |" + " --- |" * len(canales))
    for g, rs in por.items():
        p(f"| {g} | " + " | ".join(
            mediana([float(r[f'error_1_2s_{c}']) for r in rs]) for c in canales) + " |")
    p()

f12s = leer("stop_*.csv")
if f12s:
    d = [float(r["deriva_max_1s"]) for r in f12s]
    a = [float(r["avance_medio_al_stop"]) for r in f12s]
    p("## STOP\n")
    p(f"N = {len(f12s)} | deriva máx. mediana 1 s después del STOP = {mediana(d)} | "
      f"avance medio del gesto al momento del STOP = {100 * st.mean(a):.0f} %\n")

# ---------------- 13: voz ----------------
f13 = leer("voz_*.csv")
if f13:
    p("## Voz: Whisper + LLM\n")
    p("| Condición | Ensayos | Precisión de etiqueta | Transcripción exacta | WER medio | "
      "Latencia Whisper mediana (s) | Latencia LLM mediana (s) | Total mediana (s) |")
    p("| --- | --- | --- | --- | --- | --- | --- | --- |")
    por = defaultdict(list)
    for r in f13:
        por[r["condicion"]].append(r)
    for c, rs in por.items():
        ok = sum(int(r["correcta"]) for r in rs)
        ex = sum(int(r["transcripcion_exacta"]) for r in rs)
        p(f"| {c} | {len(rs)} | {pct(ok, len(rs))} | {pct(ex, len(rs))} | "
          f"{st.mean(float(r['wer']) for r in rs):.2f} | "
          f"{mediana([float(r['latencia_whisper_s']) for r in rs])} | "
          f"{mediana([float(r['latencia_llm_s']) for r in rs])} | "
          f"{mediana([float(r['latencia_total_s']) for r in rs])} |")
    # dónde se origina el error
    p("\nOrigen de los errores de etiqueta:\n")
    for c, rs in por.items():
        mal = [r for r in rs if r["correcta"] == "0"]
        por_whisper = sum(1 for r in mal if float(r["wer"]) > 0)
        p(f"- {c}: {len(mal)} errores; {por_whisper} con transcripción imperfecta, "
          f"{len(mal) - por_whisper} con transcripción exacta (error del LLM)")
    p()

if not (f11 or f12 or f13):
    p("No hay CSV en resultados/. Corre primero 11, 12 o 13.")
else:
    with open(os.path.join(D, "resumen.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lineas))
    print(f"\nResumen guardado en {os.path.join(D, 'resumen.md')}")
