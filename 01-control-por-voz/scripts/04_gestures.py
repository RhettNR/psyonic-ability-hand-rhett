from ah_wrapper import AHSerialClient
import time

print("Conectando con PSYONIC Ability Hand...")

client = AHSerialClient()

try:
    time.sleep(2)

    # Posición donde se encuentra la mano al iniciar el programa.
    home = client.hand.get_position()

    print("\nPosicion base:")
    print(home)

    # ---------------------------------------------------------
    # GESTOS
    # Todos son relativos a la postura inicial.
    # Los valores son deliberadamente conservadores.
    # ---------------------------------------------------------

    def send_pose(name, offsets):
        target = [
            home[i] + offsets[i]
            for i in range(6)
        ]

        print(f"\nEjecutando: {name}")
        print("Objetivo:", [round(x, 2) for x in target])

        client.set_position(target)
        time.sleep(2)

    def mano_abierta():
        send_pose(
            "MANO ABIERTA",
            [
                -20,   # indice
                -20,   # medio
                -20,   # anular
                -20,   # menique
                -15,   # pulgar se aleja de la palma
                +10    # pulgar rota hacia afuera
            ]
        )

    def puno():
        send_pose(
            "PUÑO",
            [
                +25,   # indice
                +25,   # medio
                +25,   # anular
                +25,   # menique
                +18,   # pulgar hacia la palma
                -12    # pulgar hacia adentro
            ]
        )

    def senalar():
        send_pose(
            "SEÑALAR",
            [
                -15,   # indice abierto
                +25,   # medio cerrado
                +25,   # anular cerrado
                +25,   # menique cerrado
                +12,   # pulgar hacia palma
                -8     # pulgar ligeramente hacia dentro
            ]
        )

    def regresar():
        print("\nRegresando a posicion base...")
        client.set_position(home)
        time.sleep(2)

    # ---------------------------------------------------------
    # INTERFAZ
    # ---------------------------------------------------------

    print("""
GESTOS DISPONIBLES

open     -> mano abierta
fist     -> puño
point    -> señalar
home     -> posición inicial
quit     -> terminar
""")

    while True:

        command = input("Gesto: ").strip().lower()

        if command == "open":
            mano_abierta()

        elif command == "fist":
            puno()

        elif command == "point":
            senalar()

        elif command == "home":
            regresar()

        elif command == "quit":
            break

        elif command == "":
            continue

        else:
            print("Comando no reconocido.")

except KeyboardInterrupt:
    print("\nPrograma detenido manualmente.")

finally:

    print("\nRegresando a posicion base...")
    client.set_position(home)
    time.sleep(1)

    client.close()

    print("Conexion cerrada.")