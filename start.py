"""Create an isolated environment on first launch."""
import os
from pathlib import Path
import subprocess
import sys
import venv

root = Path(__file__).resolve().parent
os.chdir(root)
if sys.version_info < (3, 11):
    raise SystemExit("Please install Python 3.12 or 3.13.")
env = root / ".venv"
python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
marker = env / ".pianopress-requirements"
requirements = (root / "requirements.txt").read_bytes()
if not python.is_file():
    venv.create(env, with_pip=True)
    marker.unlink(missing_ok=True)
if "--update" in sys.argv or not marker.exists() or marker.read_bytes() != requirements:
    print("Installing PianoPress dependencies in .venv ...", flush=True)
    subprocess.run([str(python), "-I", "-m", "pip", "install", "--upgrade", "-r", "requirements.txt"], check=True)
    marker.write_bytes(requirements)
raise SystemExit(subprocess.call([str(python), "-Es", "app.py", *[arg for arg in sys.argv[1:] if arg != "--update"]]))
