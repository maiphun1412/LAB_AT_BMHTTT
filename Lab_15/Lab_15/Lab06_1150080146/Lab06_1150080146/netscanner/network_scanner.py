from scapy.all import ARP, Ether, conf, srp
import requests


def get_vendor(mac):
    try:
        url = "https://api.macvendors.com/" + mac
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            return response.text.strip()
    except requests.RequestException:
        pass
    return "Unknown"


if __name__ == "__main__":
    try:
        iface, my_ip, gateway = conf.route.route("0.0.0.0")
        card = conf.ifaces.dev_from_networkname(iface)
    except (ValueError, OSError, KeyError):
        raise SystemExit("Khong tim thay card mang.")

    print("Card mang dang dung:", card.name)
    print("IP cua may nay     :", my_ip)
    print("Gateway (dich)     :", gateway)
    if gateway == "0.0.0.0":
        raise SystemExit("Hay ket noi hotspot dien thoai.")
    ok = input("Mang rieng cua ban (hotspot/Wi-Fi nha)? (y/N): ")
    if ok.strip().lower() != "y":
        raise SystemExit("Dung lai. Chi chay tren mang cua minh.")
    choice = input("Tra cuu hang qua Internet? (y/N): ")

    # Chi hoi MAC cua mot dia chi gateway da xac nhan.
    query = Ether(dst="ff:ff:ff:ff:ff:ff") / ARP(pdst=gateway)
    answered, _ = srp(query, iface=iface, timeout=3, verbose=False)

    print("Devices on the local network:")
    if not answered:
        print("No ARP reply")
    for _, reply in answered:
        vendor = "Skipped"
        if choice.strip().lower() == "y":
            vendor = get_vendor(reply.hwsrc)
        print(f"IP: {reply.psrc}, MAC: {reply.hwsrc}, "
              f"Vendor: {vendor}")
