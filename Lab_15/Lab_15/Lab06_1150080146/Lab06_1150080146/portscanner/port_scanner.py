import socket
from os import getenv

TARGET = "127.0.0.1"
PORT = int(getenv("LAB6_PORT", "8080"))
PORTS = [80, 443, PORT]

for port in PORTS:
    try:
        with socket.create_connection((TARGET, port), timeout=3):
            print(f"{TARGET}:{port} OPEN")
    except ConnectionRefusedError:
        print(f"{TARGET}:{port} CLOSED (refused)")
    except OSError as error:
        print(f"{TARGET}:{port} UNKNOWN ({error})")
