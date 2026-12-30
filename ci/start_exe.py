"""CI on Windows: starts the built BC Cloud.exe and waits for its window. python ci/start_exe.py "dist/BC Cloud.exe" """
import ctypes
import subprocess
import sys
import time
from pathlib import Path

from PIL import ImageGrab

u = ctypes.windll.user32
Path("screens").mkdir(exist_ok=True)
subprocess.Popen([sys.argv[1]])
found = 0
for _ in range(60):
    time.sleep(1)
    found = u.FindWindowW(None, "BC Cloud") or u.FindWindowW(None, "BC Cloud · Login")
    if found and u.IsWindowVisible(found):
        break
time.sleep(15)
ImageGrab.grab().save("screens/exe.png")
found = u.FindWindowW(None, "BC Cloud") or u.FindWindowW(None, "BC Cloud · Login")
print("window:", bool(found and u.IsWindowVisible(found)))
for log in Path(r"C:\ProgramData\BC Cloud").rglob("*.log"):
    text = log.read_text("utf-8", "replace")
    print(f"--- {log}\n{text[-3000:]}")
    if "Traceback" in text:
        sys.exit("an error is in the log")
sys.exit(0 if found and u.IsWindowVisible(found) else "no window")
