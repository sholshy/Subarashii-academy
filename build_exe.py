import glob
import os
import subprocess
import sys

import PyInstaller.__main__

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)

# Generar keygen.wav automáticamente si no existe (usa solo librería estándar)
if not os.path.exists("keygen.wav") and os.path.exists("make_keygen_wav.py"):
    print("Generando keygen.wav...")
    subprocess.run([sys.executable, "make_keygen_wav.py"], check=False)

# Archivos y carpetas de recursos a incluir junto al ejecutable
added_files = [
    ("app_icon.ico", "."),
    ("yugi_dance.gif", "."),
    ("keygen.wav", "."),
    ("background.png", "."),
    ("Orbitron-Black.ttf", "."),
    ("templates", "templates"),
    ("static", "static"),
    ("mock_server", "mock_server"),
    ("data/achievements/catalog.json", "data/achievements"),
    ("data/missions/catalog.json", "data/missions"),
    ("data/accessories_inventory.json", "data"),
]

# Expandir banlists JSON explícitamente
for banlist_file in sorted(glob.glob("*_banlist.json")):
    added_files.append((banlist_file, "."))

sep = os.pathsep  # ';' en Windows, ':' en Linux/macOS
add_data_args = []
for src, dst in added_files:
    if os.path.exists(src):
        add_data_args.append(f"--add-data={src}{sep}{dst}")
    else:
        print(f"[Aviso] Recurso opcional no encontrado, se omitirá: {src}")

hidden_imports = [
    "PIL._tkinter_finder",
    "matplotlib.backends.backend_tkagg",
    "pyttsx3.drivers",
    "pyttsx3.drivers.sapi5",
    "academy_ui",
    "academy.analysis_ui",
    "public_web",
    "qrcode",
    "requests",
    "flask",
    "werkzeug",
]

if sys.platform == "win32":
    hidden_imports.extend([
        "win32print",
        "win32ui",
        "win32con",
        "pywintypes",
    ])

hidden_import_args = [f"--hidden-import={mod}" for mod in hidden_imports]

icon_arg = "--icon=app_icon.ico" if os.path.exists("app_icon.ico") else "--icon=NONE"

args = [
    "main.py",
    "--name=YGO_Tools",
    "--onedir",
    "--windowed",
    icon_arg,
    "--clean",
    "--noconfirm",
    "--collect-all=customtkinter",
    "--collect-submodules=academy",
] + add_data_args + hidden_import_args

if "--onefile" in sys.argv:
    args.remove("--onedir")
    args.append("--onefile")

print("Iniciando empaquetado con PyInstaller...")
PyInstaller.__main__.run(args)
print("Empaquetado completado. Revisa la carpeta 'dist/YGO_Tools'")
