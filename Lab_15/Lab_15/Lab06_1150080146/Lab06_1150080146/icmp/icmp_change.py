from pathlib import Path
from scapy.all import ICMP, IP, Raw, rdpcap, wrpcap

BASE = Path(__file__).resolve().parent
source = BASE / "icmp_original.pcap"
output = BASE / "icmp_modified.pcap"
output.unlink(missing_ok=True)

if source.exists():
    packets = rdpcap(str(source))
    if not packets or IP not in packets[0]:
        raise SystemExit("Tep pcap khong hop le. Bat lai ping.")
    original = packets[0][IP]
    if ICMP not in original or original[ICMP].type != 8:
        raise SystemExit("Can goi Echo Request. Bat lai ping.")
    if original.src != "127.0.0.1" or original.dst != "127.0.0.1":
        raise SystemExit("Chi dung goi ping loopback cua Lab 6.")
    print("Source: captured local echo request")
else:
    # Goi tao trong RAM; khong gui len mang.
    original = (IP(src="127.0.0.1", dst="127.0.0.1")
                / ICMP() / Raw(b"LAB6"))
    print("Source: offline practice packet")

modified = original.copy()
modified[ICMP].remove_payload()
modified[ICMP].add_payload(Raw(load=b"LAB6_MODIFIED"))
del modified[IP].len
del modified[IP].chksum
del modified[ICMP].chksum
modified = IP(bytes(modified))

print("Original payload:", bytes(original[ICMP].payload))
print("Modified payload:", bytes(modified[ICMP].payload))
print("Source and destination remain unchanged.")
modified.show()
wrpcap(str(output), [modified])
print("Saved: icmp_modified.pcap (not transmitted)")
