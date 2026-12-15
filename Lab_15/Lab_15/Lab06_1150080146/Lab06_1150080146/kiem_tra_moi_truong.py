from pathlib import Path
import os
import sys

print("Python:", sys.version.split()[0])
print("Dang dung:", sys.executable)

try:
    import psutil
    import requests
    import scapy
    import telegram
except ModuleNotFoundError as error:
    print("[LOI] Thieu thu vien:", error.name)
    print("Quay lai Muc 1.3, Buoc 2.")
    raise SystemExit(1)

print("[OK] Thu vien:", "scapy", scapy.__version__)
print("[OK] requests:", requests.__version__)
print("[OK] psutil:", psutil.__version__)
print("[OK] telegram:", telegram.__version__)

if sys.platform == "win32":
    root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    if (root / "System32" / "Npcap").is_dir():
        print("[OK] Da cai Npcap")
    else:
        print("[LOI] Chua thay Npcap. Xem Muc 1.2, Buoc 4.")

from scapy.all import conf

loopback = None
for card in conf.ifaces.values():
    if "npf_loopback" in card.network_name.lower():
        loopback = card
        break
    if card.name == "lo":
        loopback = card
        break

if loopback is not None:
    print("[OK] Card Loopback:", loopback.name)
else:
    print("[LOI] Khong thay Loopback. Xem Muc 1.2.")

try:
    iface, my_ip, gateway = conf.route.route("0.0.0.0")
    card = conf.ifaces.dev_from_networkname(iface)
    print("[i] Card dang vao mang:", card.name)
    print("[i] IP may nay:", my_ip, "| Gateway:", gateway)
except (ValueError, OSError, KeyError):
    print("[i] Chua xac dinh card mang. Kiem tra ket noi.")
