"""Uruchamia Studio czcionek: przy pierwszym starcie przygotowuje środowisko, potem otwiera aplikację w przeglądarce."""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
MIN = (3, 10)


def ensure_python():
    if sys.version_info >= MIN:
        return
    for minor in (14, 13, 12, 11, 10):
        name = f"python3.{minor}"
        for exe in (shutil.which(name), f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}"):
            if exe and Path(exe).exists():
                os.execv(exe, [exe, str(Path(__file__).resolve()), *sys.argv[1:]])
    sys.exit("Potrzebny jest Python 3.10 lub nowszy: https://www.python.org/downloads/")


def ensure_env():
    py = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    req = ROOT / "requirements.txt"
    marker = VENV / ".gotowe"
    want = hashlib.sha1(req.read_bytes()).hexdigest()
    if py.exists() and marker.exists() and marker.read_text() == want:
        return py
    print("Pierwsze uruchomienie: przygotowuję środowisko (około minuty, potrzebny internet)...", flush=True)
    subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV)], check=True)
    r = subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                        "--only-binary", ":all:", "-r", str(req)])
    if r.returncode:
        sys.exit("Nie udało się zainstalować bibliotek. Sprawdź połączenie z internetem albo użyj Pythona 3.10-3.14.")
    marker.write_text(want)
    return py


if __name__ == "__main__":
    ensure_python()
    py = ensure_env()
    try:
        sys.exit(subprocess.run([str(py), str(ROOT / "app" / "server.py"), *sys.argv[1:]]).returncode)
    except KeyboardInterrupt:
        pass
