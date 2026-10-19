from ah_wrapper import AHSerialClient
import time

STEP = 5.0

names = [
    "Indice",
    "Medio",
    "Anular",
    "Menique",
    "Pulgar flexion",
    "Pulgar rotacion"
]

print("Conectando con PSYONIC Ability Hand...")

client = AHSerialClient()

try:
    time.sleep(2)

    original = client.hand.get_position()
    target = original.copy()

    print("\nPosicion inicial:")
    for i, value in enumerate(target):
        print(f"{i}: {names[i]} = {value:.2f}")

    print("""
COMANDOS

0+   aumenta indice
0-   disminuye indice

1+ / 1-   medio
2+ / 2-   anular
3+ / 3-   menique
4+ / 4-   flexion pulgar
5+ / 5-   rotacion pulgar

show      mostrar posiciones actuales
reset     regresar a posicion inicial
quit      terminar
""")

    while True:

        command = input("Comando: ").strip().lower()

        if command == "quit":
            break

        if command == "show":
            print("\nPosiciones:")
            for i, value in enumerate(target):
                print(f"{i}: {names[i]} = {value:.2f}")
            continue

        if command == "reset":
            target = original.copy()
            client.set_position(target)
            print("Regresando a posicion inicial.")
            time.sleep(1)
            continue

        if len(command) == 2:
            try:
                joint = int(command[0])
                direction = command[1]

                if joint < 0 or joint > 5:
                    print("Canal invalido.")
                    continue

                if direction == "+":
                    target[joint] += STEP

                elif direction == "-":
                    target[joint] -= STEP

                else:
                    print("Usa + o -")
                    continue

                print(
                    f"{names[joint]} -> "
                    f"{target[joint]:.2f}"
                )

                client.set_position(target)
                time.sleep(0.5)

            except ValueError:
                print("Comando invalido.")

        else:
            print("Comando no reconocido.")

finally:

    print("\nRegresando a posicion inicial...")
    client.set_position(original)
    time.sleep(1)

    client.close()

    print("Conexion cerrada.")