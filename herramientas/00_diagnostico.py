"""
00 — Diagnóstico de la conexión con la PSYONIC Ability Hand.

NO mueve la mano: solo lee. Córrelo ANTES que 01_test_connection.py,
desde la misma carpeta y con el mismo Python:

    py 00_diagnostico.py
    py 00_diagnostico.py COM3        # si quieres forzar un puerto

Revisa, en orden:
  1. Qué Python se está usando.
  2. De dónde se importa ah_wrapper (la librería oficial se instala con
     `pip install ability_hand`) y si es la versión correcta.
  3. Qué puertos COM ve Windows y cuál es el adaptador CP210x.
  4. Que el puerto no esté ocupado por otro programa.
  5. Que la mano responda y mande posiciones reales (no todo en cero).
"""

import importlib
import importlib.metadata as md
import os
import sys
import time

OK, MAL, AVISO = "[ OK ]", "[FALLA]", "[AVISO]"
problemas = []


def titulo(t):
    print(f"\n=== {t} ===")


# 1) Python -----------------------------------------------------------
titulo("1. Python")
print(f"{OK} {sys.executable}")
print(f"      versión {sys.version.split()[0]}")
en_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
print(f"{OK if en_venv else AVISO} entorno virtual activo: {en_venv}")

# 2) Librería ---------------------------------------------------------
titulo("2. Librería ah_wrapper")
carpeta_script = os.path.dirname(os.path.abspath(__file__))
for nombre in ("ah_wrapper.py", "ah_wrapper"):
    ruta = os.path.join(carpeta_script, nombre)
    if os.path.exists(ruta):
        print(f"{MAL} Hay un '{nombre}' en esta carpeta ({ruta}).")
        print("        Python lo usa EN LUGAR de la librería oficial.")
        problemas.append(f"Renombra o borra {ruta}")

try:
    version = md.version("ability_hand")
    print(f"{OK} paquete oficial 'ability_hand' instalado: versión {version}")
except md.PackageNotFoundError:
    version = None
    print(f"{MAL} el paquete oficial 'ability_hand' NO está instalado en este Python")
    problemas.append("Instala la librería oficial: py -m pip install ability_hand==0.2.2")

try:
    ah = importlib.import_module("ah_wrapper")
    print(f"      ah_wrapper se importa desde: {getattr(ah, '__file__', '?')}")
    from ah_wrapper import AHSerialClient  # noqa: F401
    from ah_wrapper import hand as hand_mod
    if hasattr(hand_mod, "Hand") and hasattr(hand_mod.Hand, "get_current"):
        print(f"{OK} la clase Hand tiene get_position() y get_current()")
    else:
        print(f"{MAL} esta ah_wrapper no es la oficial (no tiene Hand.get_current)")
        problemas.append("La ah_wrapper importada no es la oficial de PSYONIC")
except Exception as exc:
    print(f"{MAL} no se pudo importar ah_wrapper: {exc!r}")
    problemas.append("Instala la librería oficial: py -m pip install ability_hand==0.2.2")

# 3) Puertos ----------------------------------------------------------
titulo("3. Puertos serie")
puerto_cp210x = None
try:
    from serial.tools import list_ports
    puertos = list(list_ports.comports())
    if not puertos:
        print(f"{MAL} Windows no ve ningún puerto COM")
        problemas.append("Conecta el adaptador USB y revisa el driver CP210x en el Administrador de dispositivos")
    for p in puertos:
        es_cp = "CP210" in (p.description or "") or (p.vid == 0x10C4)
        marca = OK if es_cp else "      "
        print(f"{marca} {p.device}: {p.description}")
        if es_cp:
            puerto_cp210x = p.device
    if puertos and not puerto_cp210x:
        print(f"{AVISO} ningún puerto es Silicon Labs CP210x")
        problemas.append("Instala el driver CP210x de Silicon Labs y reconecta el adaptador")
except ImportError:
    print(f"{MAL} falta pyserial")
    problemas.append("py -m pip install pyserial")

puerto = sys.argv[1] if len(sys.argv) > 1 else puerto_cp210x

# 4) Puerto libre -----------------------------------------------------
if puerto:
    titulo(f"4. ¿{puerto} está libre?")
    try:
        import serial
        s = serial.Serial(puerto, 460800, timeout=0.2)
        s.close()
        print(f"{OK} {puerto} se puede abrir")
    except Exception as exc:
        print(f"{MAL} no se pudo abrir {puerto}: {exc}")
        problemas.append(f"Cierra cualquier otro programa que use {puerto} "
                         "(otra terminal con un script, Arduino IDE, PuTTY, etc.)")

# 5) Respuesta de la mano ----------------------------------------------
if puerto and not problemas:
    titulo("5. Respuesta de la mano (solo lectura, 2 s)")
    from ah_wrapper import AHSerialClient
    client = AHSerialClient(port=puerto, baud_rate=460800)
    try:
        time.sleep(2)
        pos = client.hand.get_position()
        cur = client.hand.get_current()
        print(f"      posición: {pos}")
        print(f"      corriente: {cur}")
        if pos is None or all(abs(x) < 1e-6 for x in pos):
            print(f"{MAL} la mano no está mandando datos (todo en cero)")
            problemas.append("Revisa que la mano esté ENCENDIDA (batería/fuente) y el cable de datos bien conectado")
        else:
            print(f"{OK} la mano responde con posiciones reales")
    finally:
        client.close()

# Resumen ---------------------------------------------------------------
titulo("Resultado")
if problemas:
    print("Corrige esto, en este orden, y vuelve a correr el diagnóstico:")
    for i, p in enumerate(dict.fromkeys(problemas), 1):
        print(f"  {i}. {p}")
else:
    print("Todo bien: ya puedes correr 01_test_connection.py")
