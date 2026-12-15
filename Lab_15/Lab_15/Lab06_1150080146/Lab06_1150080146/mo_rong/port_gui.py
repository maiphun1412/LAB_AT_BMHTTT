import socket
from os import getenv
import tkinter as tk

TARGET = "127.0.0.1"
PORT = int(getenv("LAB6_PORT", "8080"))
PORTS = [80, 443, PORT]


def scan():
    output.delete("1.0", tk.END)
    for port in PORTS:
        try:
            with socket.create_connection((TARGET, port), timeout=3):
                state = "OPEN"
        except ConnectionRefusedError:
            state = "CLOSED (refused)"
        except OSError as error:
            state = f"UNKNOWN ({error})"
        output.insert(tk.END, f"{TARGET}:{port} {state}\n")


window = tk.Tk()
window.title("Lab 6 - Port Scanner")
tk.Label(window, text="Kiem tra 3 cong tren may minh").pack(padx=10, pady=5)
tk.Button(window, text="Quet", command=scan).pack(pady=5)
output = tk.Text(window, width=62, height=8)
output.pack(padx=10, pady=10)
window.mainloop()
