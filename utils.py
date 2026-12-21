import unicodedata
import re
import os
import sys

def get_resource_path(relative_path):
    """Obtiene la ruta absoluta al recurso, funciona en dev y en PyInstaller"""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def get_appdata_dir():
    """Obtiene la ruta a AppData para guardar base de datos y caché con permisos"""
    appdata = os.getenv('APPDATA')
    if appdata:
        path = os.path.join(appdata, "YGO_Tools")
    else:
        path = os.path.join(os.path.expanduser("~"), ".ygo_tools")
    try:
        os.makedirs(path, exist_ok=True)
        return path
    except Exception:
        # Fallback seguro a directorio local si AppData no es accesible
        base_dir = os.path.abspath(os.path.dirname(__file__))
        return base_dir

def normalize_player_name(name: str) -> str:
    """
    Normalizes a player name to ensure robust matching.
    - Removes leading/trailing spaces
    - Replaces multiple spaces with a single space
    - Converts to lowercase
    - Removes diacritics (accents, etc)
    """
    if not name:
        return ""
    
    # Trim and normalize spaces
    name = name.strip()
    name = re.sub(r'\s+', ' ', name)
    
    # Lowercase
    name = name.lower()
    
    # Remove accents
    name = ''.join(c for c in unicodedata.normalize('NFD', name)
                  if unicodedata.category(c) != 'Mn')
    
    return name

PUNCTUALITY_TOLERANCE_MINUTES = 5
PUNCTUALITY_POINTS = 1


def parse_iso_to_local_datetime(iso_str: str):
    """Convierte una cadena ISO (típicamente UTC con sufijo Z) a datetime local naive."""
    if not iso_str:
        return None
    try:
        from datetime import datetime
        s = str(iso_str).strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        elif "T" in s and not ("+" in s or "-" in s[10:]):
            s = s + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone().replace(tzinfo=None)
        return dt
    except Exception:
        return None


def is_checkin_punctual(checked_in_at: str, tournament_date: str, scheduled_time: str,
                        tolerance_minutes: int = PUNCTUALITY_TOLERANCE_MINUTES) -> bool:
    """
    Evalúa si el check-in en Sala QR fue puntual respecto a la fecha y hora programadas
    del torneo, aplicando la tolerancia en minutos (por defecto <= HH:MM + 5 min).
    """
    if not checked_in_at or not tournament_date or not scheduled_time:
        return False

    checkin_dt = parse_iso_to_local_datetime(checked_in_at)
    if checkin_dt is None:
        return False

    from datetime import datetime, timedelta

    parsed_date = None
    d_clean = str(tournament_date).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%m-%y", "%d/%m/%y"):
        try:
            parsed_date = datetime.strptime(d_clean, fmt)
            break
        except ValueError:
            pass
    if parsed_date is None:
        return False

    t_clean = str(scheduled_time).strip()
    parts = t_clean.split(":")
    if len(parts) < 2:
        return False
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError:
        return False

    # Permitir hasta el segundo 59 del minuto límite para coincidir con el horario HH:MM mostrado en sala
    deadline = datetime(parsed_date.year, parsed_date.month, parsed_date.day, hour, minute, 59, 999999) + timedelta(minutes=int(tolerance_minutes))
    return checkin_dt <= deadline


def format_iso_to_local_time(iso_str: str) -> str:
    """Convierte una cadena de fecha/hora ISO (típicamente UTC) a hora local en formato 24h (HH:MM)."""
    if not iso_str:
        return "-"
    dt_local = parse_iso_to_local_datetime(iso_str)
    if dt_local is not None:
        return dt_local.strftime("%H:%M")
    if "T" in str(iso_str):
        return str(iso_str).split("T")[1][:5]
    return str(iso_str)[:5]

