import time
from pathlib import Path
import psutil

# Ban sao mo rong them Disk (nhanh ngoai tuyen); khong gui Telegram.
for i in range(3):
    cpu = psutil.cpu_percent(interval=1)
    ram = psutil.virtual_memory().percent
    text = (f"Lab 6 | Sample {i + 1}\n"
            f"CPU: {cpu:.1f}%\nRAM: {ram:.1f}%")
    disk = psutil.disk_usage(Path.home().anchor).percent
    text += f"\nDisk: {disk:.1f}%"
    print("Local:", text.replace("\n", " | "), flush=True)
    if i < 2:
        time.sleep(60)
