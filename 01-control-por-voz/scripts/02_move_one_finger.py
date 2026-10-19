from ah_wrapper import AHSerialClient
import time

print("Conectando con PSYONIC Ability Hand...")

client = AHSerialClient()

try:
    time.sleep(2)

    # Leer posición actual
    current = client.hand.get_position()
    print("Posicion inicial:")
    print(current)

    # Copiar la postura actual para no mover los otros dedos
    target = current.copy()

    # Mover SOLO el indice 5 grados aproximadamente
    target[0] = current[0] + 5

    print("\nMoviendo indice suavemente...")
    print("Objetivo:", target)

    client.set_position(target)

    time.sleep(2)

    print("\nRegresando a posicion inicial...")
    client.set_position(current)

    time.sleep(2)

    print("\nPrueba terminada.")

finally:
    client.close()
    print("Conexion cerrada.")