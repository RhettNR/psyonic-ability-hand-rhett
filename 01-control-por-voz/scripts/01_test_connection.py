from ah_wrapper import AHSerialClient
import time

print("Buscando PSYONIC Ability Hand...")

client = AHSerialClient()

try:
    time.sleep(2)

    print("Conexion creada.")
    print("Posicion actual:")
    print(client.hand.get_position())

    print("Corriente actual:")
    print(client.hand.get_current())

    print("\nPrueba terminada correctamente.")

finally:
    client.close()
    print("Conexion cerrada.")