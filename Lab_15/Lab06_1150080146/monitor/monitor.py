import logging
import platform
import time
from pathlib import Path
import psutil

LOG = Path(__file__).with_name("system_monitor.log")
logging.basicConfig(filename=LOG, level=logging.INFO,
                    filemode="w",
                    format="%(asctime)s %(message)s", encoding="utf-8")


def log_info(message):
    print(message, flush=True)
    logging.info(message)


def monitor_system():
    log_info(f"CPU: {psutil.cpu_percent(interval=1):.1f}%")
    log_info(f"Memory: {psutil.virtual_memory().percent:.1f}%")
    log_info(f"OS: {platform.system()} {platform.release()}")
    log_info(f"Python: {platform.python_version()}")
    disk = psutil.disk_usage(Path.home().anchor)
    log_info(f"Disk: {disk.percent:.1f}%")
    net = psutil.net_io_counters()
    if net is not None:
        log_info(f"Network: sent={net.bytes_sent}, "
                 f"recv={net.bytes_recv}")
    else:
        log_info("Network: unavailable")
    log_info("Processes (up to 5):")
    for proc in list(psutil.process_iter(["pid", "name"]))[:5]:
        log_info(f"  PID={proc.info['pid']} Name={proc.info['name']}")


if __name__ == "__main__":
    try:
        for i in range(3):
            log_info(f"--- Sample {i + 1} ---")
            monitor_system()
            if i < 2:
                time.sleep(10)
        print("Saved:", LOG.name)
    except KeyboardInterrupt:
        print("Stopped by user.")
