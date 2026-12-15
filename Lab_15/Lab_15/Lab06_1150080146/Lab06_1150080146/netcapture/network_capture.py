from os import getenv
from scapy.all import IP, TCP, conf, sniff

PORT = int(getenv("LAB6_PORT", "8080"))


def find_loopback():
    for card in conf.ifaces.values():
        if "npf_loopback" in card.network_name.lower():
            return card
        if card.name == "lo":
            return card
    raise SystemExit("Khong thay Loopback. Kiem tra Npcap.")


def show_packet(packet):
    if IP in packet and TCP in packet:
        ip, tcp = packet[IP], packet[TCP]
        print(f"{ip.src}:{tcp.sport} -> {ip.dst}:{tcp.dport} "
              f"Flags={tcp.flags} Len={len(packet)}")


if __name__ == "__main__":
    iface = find_loopback()
    print("Dang nghe tren card:", iface.name)
    bpf = f"tcp and port {PORT} and host 127.0.0.1"
    sniff(iface=iface, filter=bpf, prn=show_packet,
          timeout=30, count=20, store=False,
          started_callback=lambda: print(
              f"Listening for local TCP {PORT} (30 seconds)...",
              flush=True))
    print("Capture finished.")
