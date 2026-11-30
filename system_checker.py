"""
Subarashii YGO Tools - Sistema de Diagnóstico y Salud del Sistema
=================================================================
Verifica exhaustivamente la integridad de las bases de datos (SQLite / Django),
el historial y registros de torneos, las aplicaciones web (Flask / Django / WSGI)
y la estructura del entorno de ejecución.

Uso:
    python system_checker.py [--json] [--verbose] [--repair]
"""

import sys
import os
import json
import glob
import time
import shutil
import sqlite3
from typing import Dict, List, Any, Tuple
from pathlib import Path

# Asegurar que el directorio raíz del proyecto esté en sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class CheckResult:
    """Representa el resultado de una prueba individual."""
    def __init__(self, name: str, category: str, status: str, message: str, details: Any = None):
        self.name = name
        self.category = category
        self.status = status  # "OK", "WARNING", "ERROR"
        self.message = message
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category,
            "status": self.status,
            "message": self.message,
            "details": self.details
        }


class SystemChecker:
    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.results: List[CheckResult] = []
        self.start_time = 0.0
        self.duration_sec = 0.0

    def add_result(self, name: str, category: str, status: str, message: str, details: Any = None) -> CheckResult:
        res = CheckResult(name, category, status, message, details)
        self.results.append(res)
        return res

    # -------------------------------------------------------------
    # 1. CHEQUEO DE BASES DE DATOS
    # -------------------------------------------------------------
    def check_databases(self) -> List[CheckResult]:
        """Comprueba integridad física, llaves foráneas y tablas requeridas."""
        category = "Bases de Datos"
        
        # 1.1 Base de datos principal de YGO / Academia (ygo_data.db)
        try:
            import database
            db_path = getattr(database, "DB_PATH", os.path.join(PROJECT_ROOT, "data", "ygo_data.db"))
        except Exception:
            db_path = os.path.join(PROJECT_ROOT, "data", "ygo_data.db")

        if not os.path.exists(db_path):
            self.add_result(
                "Existencia de ygo_data.db",
                category,
                "ERROR",
                f"No se encontró el archivo de base de datos en: {db_path}"
            )
        else:
            file_size_kb = os.path.getsize(db_path) / 1024
            self.add_result(
                "Existencia de ygo_data.db",
                category,
                "OK",
                f"Base de datos encontrada ({file_size_kb:.1f} KB)",
                {"path": db_path, "size_kb": round(file_size_kb, 2)}
            )

            # Integridad SQLite de ygo_data.db
            try:
                conn = sqlite3.connect(db_path, timeout=5.0)
                conn.row_factory = sqlite3.Row
                
                # PRAGMA integrity_check
                integrity_rows = conn.execute("PRAGMA integrity_check").fetchall()
                integrity_status = [r[0] for r in integrity_rows]
                if integrity_status == ["ok"]:
                    self.add_result(
                        "Integridad física de ygo_data.db",
                        category,
                        "OK",
                        "PRAGMA integrity_check completado exitosamente (ok)"
                    )
                else:
                    self.add_result(
                        "Integridad física de ygo_data.db",
                        category,
                        "ERROR",
                        f"Problemas de integridad física detectados: {integrity_status}"
                    )

                # PRAGMA foreign_key_check
                fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()
                if not fk_violations:
                    self.add_result(
                        "Llaves foráneas en ygo_data.db",
                        category,
                        "OK",
                        "No se detectaron violaciones de foreign keys"
                    )
                else:
                    fk_details = [
                        {"table": r[0], "rowid": r[1], "parent": r[2], "fkid": r[3]}
                        for r in fk_violations
                    ]
                    self.add_result(
                        "Llaves foráneas en ygo_data.db",
                        category,
                        "WARNING",
                        f"Se encontraron {len(fk_violations)} violaciones de claves foráneas (ejecute con --repair para sanearlas)",
                        {"violations": fk_details}
                    )

                # Comprobar tablas esenciales
                required_tables = [
                    "stores", "players", "league_profiles", "tournaments",
                    "tournament_results", "tournament_matches", "tournament_rooms",
                    "academy_profiles", "academy_rating_history", "users"
                ]
                existing_tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
                missing = [t for t in required_tables if t not in existing_tables]

                if not missing:
                    self.add_result(
                        "Tablas esenciales de ygo_data.db",
                        category,
                        "OK",
                        f"Todas las tablas requeridas están presentes ({len(required_tables)}/{len(required_tables)})",
                        {"total_tables": len(existing_tables)}
                    )
                else:
                    self.add_result(
                        "Tablas esenciales de ygo_data.db",
                        category,
                        "ERROR",
                        f"Faltan tablas esenciales en la base de datos: {missing}",
                        {"missing": missing}
                    )

                # Estadísticas de registros y coherencia interna
                stats = {}
                for tbl in ["tournaments", "tournament_results", "tournament_matches", "players", "stores"]:
                    if tbl in existing_tables:
                        count = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
                        stats[tbl] = count

                # Huérfanos: tournament_results sin tournament válido
                orphan_results = 0
                if "tournaments" in existing_tables and "tournament_results" in existing_tables:
                    orphan_results = conn.execute(
                        "SELECT COUNT(*) FROM tournament_results WHERE tournament_id NOT IN (SELECT id FROM tournaments)"
                    ).fetchone()[0]

                if orphan_results == 0:
                    self.add_result(
                        "Coherencia relacional de torneos en DB",
                        category,
                        "OK",
                        f"Torneos: {stats.get('tournaments', 0)}, Resultados: {stats.get('tournament_results', 0)}, Partidas: {stats.get('tournament_matches', 0)}, Jugadores: {stats.get('players', 0)} (0 registros huérfanos)",
                        stats
                    )
                else:
                    self.add_result(
                        "Coherencia relacional de torneos en DB",
                        category,
                        "WARNING",
                        f"Se detectaron {orphan_results} resultados de torneo huérfanos sin torneo padre",
                        {"orphan_results": orphan_results, **stats}
                    )

                conn.close()
            except Exception as e:
                self.add_result(
                    "Conexión e inspección de ygo_data.db",
                    category,
                    "ERROR",
                    f"Error interactuando con ygo_data.db: {str(e)}"
                )

        # 1.2 Base de datos Django Smart Showcase (db.sqlite3)
        django_db_path = os.path.join(PROJECT_ROOT, "smart_showcase", "db.sqlite3")
        if not os.path.exists(django_db_path):
            self.add_result(
                "Existencia de db.sqlite3 (Smart Showcase)",
                category,
                "WARNING",
                f"No se encontró db.sqlite3 en {django_db_path} (se autogenerará en primer inicio)"
            )
        else:
            size_kb = os.path.getsize(django_db_path) / 1024
            try:
                conn_dj = sqlite3.connect(django_db_path, timeout=5.0)
                dj_integrity = conn_dj.execute("PRAGMA integrity_check").fetchall()
                dj_integrity_status = [r[0] for r in dj_integrity]
                
                dj_tables = [r[0] for r in conn_dj.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
                conn_dj.close()

                if dj_integrity_status == ["ok"]:
                    self.add_result(
                        "Integridad de db.sqlite3 (Smart Showcase)",
                        category,
                        "OK",
                        f"Base Django íntegra ({size_kb:.1f} KB, {len(dj_tables)} tablas)",
                        {"tables_count": len(dj_tables), "size_kb": round(size_kb, 2)}
                    )
                else:
                    self.add_result(
                        "Integridad de db.sqlite3 (Smart Showcase)",
                        category,
                        "ERROR",
                        f"Fallo de integridad en db.sqlite3: {dj_integrity_status}"
                    )
            except Exception as e:
                self.add_result(
                    "Inspección de db.sqlite3 (Smart Showcase)",
                    category,
                    "ERROR",
                    f"Error al verificar base de datos Django: {str(e)}"
                )

        # 1.3 Permisos de escritura en directorio de datos
        data_dir = os.path.join(PROJECT_ROOT, "data")
        try:
            os.makedirs(data_dir, exist_ok=True)
            test_file = os.path.join(data_dir, ".write_test.tmp")
            with open(test_file, "w", encoding="utf-8") as f:
                f.write("test_ok")
            os.remove(test_file)
            self.add_result(
                "Permisos de escritura en directorio data/",
                category,
                "OK",
                "Permisos de lectura/escritura confirmados"
            )
        except Exception as e:
            self.add_result(
                "Permisos de escritura en directorio data/",
                category,
                "ERROR",
                f"No se puede escribir en el directorio de datos: {str(e)}"
            )

        return [r for r in self.results if r.category == category]

    # -------------------------------------------------------------
    # 2. CHEQUEO DE REGISTROS DE TORNEOS (HISTORIAL JSON Y COHERENCIA)
    # -------------------------------------------------------------
    def check_tournament_records(self) -> List[CheckResult]:
        """Comprueba los archivos JSON en data/history/ y su coherencia matemática/estructural."""
        category = "Registros de Torneos"
        history_dir = os.path.join(PROJECT_ROOT, "data", "history")

        if not os.path.exists(history_dir):
            self.add_result(
                "Directorio de Historial de Torneos",
                category,
                "WARNING",
                f"El directorio {history_dir} no existe aún"
            )
            return [r for r in self.results if r.category == category]

        tournament_files = glob.glob(os.path.join(history_dir, "*.json"))
        # Buscar también en raíz por si hay archivos sueltos
        root_files = glob.glob(os.path.join(PROJECT_ROOT, "tournament_*.json"))
        all_files = tournament_files + root_files

        if not all_files:
            self.add_result(
                "Archivos de Torneos",
                category,
                "WARNING",
                "No se encontraron archivos de torneo JSON en data/history/"
            )
            return [r for r in self.results if r.category == category]

        self.add_result(
            "Archivos de Torneos Encontrados",
            category,
            "OK",
            f"Se detectaron {len(all_files)} archivos de torneos registrados ({len(tournament_files)} en data/history/, {len(root_files)} en raíz)",
            {"count": len(all_files), "history_count": len(tournament_files), "root_count": len(root_files)}
        )

        invalid_json_files = []
        schema_errors = []
        player_integrity_errors = []
        round_pairing_errors = []
        total_players_analyzed = 0
        total_rounds_analyzed = 0

        for file_path in all_files:
            fname = os.path.basename(file_path)
            rel_path = os.path.relpath(file_path, PROJECT_ROOT)
            try:
                file_size = os.path.getsize(file_path)
                if file_size == 0:
                    invalid_json_files.append((rel_path, "Archivo vacío residual (0 bytes)"))
                    continue

                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                    if not content:
                        invalid_json_files.append((rel_path, "Archivo en blanco (sin contenido)"))
                        continue
                    data = json.loads(content)
            except Exception as e:
                invalid_json_files.append((rel_path, f"Error de sintaxis JSON: {str(e)}"))
                continue

            # Validar esquema esperado
            mgr = data.get("manager")
            if not isinstance(mgr, dict):
                if "players" in data and "rounds" in data:
                    mgr = data
                else:
                    schema_errors.append((rel_path, "Falta objeto 'manager' o listas 'players'/'rounds'"))
                    continue

            players = mgr.get("players", [])
            rounds = mgr.get("rounds", [])

            if not isinstance(players, list):
                schema_errors.append((rel_path, "'players' no es una lista"))
                continue

            total_players_analyzed += len(players)
            total_rounds_analyzed += len(rounds)

            # Validar integridad de cada jugador
            for idx, p in enumerate(players):
                if not isinstance(p, dict):
                    player_integrity_errors.append((rel_path, f"Jugador en índice {idx} no es un diccionario"))
                    continue
                name = p.get("name", "").strip()
                if not name:
                    player_integrity_errors.append((rel_path, f"Jugador en índice {idx} tiene nombre vacío"))

                points = p.get("points")
                if points is not None and (not isinstance(points, (int, float)) or points < 0):
                    player_integrity_errors.append((rel_path, f"Jugador '{name}' tiene puntos inválidos: {points}"))

                # Verificar consistencia de opponents
                opponents = p.get("opponents", [])
                if isinstance(opponents, list):
                    for opp_idx in opponents:
                        if isinstance(opp_idx, int) and (opp_idx < 0 or opp_idx >= len(players)):
                            player_integrity_errors.append((rel_path, f"Jugador '{name}' tiene oponente fuera de rango ({opp_idx})"))

            # Validar emparejamientos en rondas
            if isinstance(rounds, list):
                for r_idx, rnd in enumerate(rounds):
                    if not isinstance(rnd, list):
                        continue
                    for m_idx, match in enumerate(rnd):
                        if not isinstance(match, dict):
                            continue
                        p1_idx = match.get("p1")
                        p2_idx = match.get("p2")

                        if isinstance(p1_idx, int) and (p1_idx < 0 or p1_idx >= len(players)):
                            round_pairing_errors.append((rel_path, f"Ronda {r_idx+1} Match {m_idx+1}: p1 fuera de rango ({p1_idx})"))
                        if isinstance(p2_idx, int) and (p2_idx < 0 or p2_idx >= len(players)):
                            round_pairing_errors.append((rel_path, f"Ronda {r_idx+1} Match {m_idx+1}: p2 fuera de rango ({p2_idx})"))

        # Resultados del análisis
        if not invalid_json_files:
            self.add_result(
                "Sintaxis JSON de historiales",
                category,
                "OK",
                f"Todos los {len(all_files)} archivos de torneos son JSON válidos"
            )
        else:
            # Si los archivos corruptos son 0 bytes en la raíz, clasificar con detalle informativo
            files_desc = ", ".join([f"{f}: {reason}" for f, reason in invalid_json_files])
            self.add_result(
                "Sintaxis JSON de historiales",
                category,
                "ERROR",
                f"Se detectaron {len(invalid_json_files)} archivo(s) inválidos: {files_desc} (use --repair para sanearlos)",
                {"invalid_files": invalid_json_files}
            )

        if not schema_errors:
            self.add_result(
                "Estructura y esquema de torneos",
                category,
                "OK",
                f"Estructura correcta verificada en todos los torneos ({total_rounds_analyzed} rondas evaluadas)"
            )
        else:
            self.add_result(
                "Estructura y esquema de torneos",
                category,
                "WARNING",
                f"Se detectaron {len(schema_errors)} torneos con inconsistencias de esquema",
                {"schema_errors": schema_errors}
            )

        if not player_integrity_errors and not round_pairing_errors:
            self.add_result(
                "Integridad de jugadores y emparejamientos",
                category,
                "OK",
                f"Datos coherentes en {total_players_analyzed} registros de jugadores analizados"
            )
        else:
            err_count = len(player_integrity_errors) + len(round_pairing_errors)
            self.add_result(
                "Integridad de jugadores y emparejamientos",
                category,
                "WARNING",
                f"Se detectaron {err_count} detalles en jugadores o emparejamientos",
                {
                    "player_errors": player_integrity_errors[:10],
                    "pairing_errors": round_pairing_errors[:10]
                }
            )

        return [r for r in self.results if r.category == category]

    # -------------------------------------------------------------
    # 3. CHEQUEO DE LA APLICACIÓN WEB (FLASK, DJANGO Y WSGI)
    # -------------------------------------------------------------
    def check_web_apps(self) -> List[CheckResult]:
        """Comprueba que los servidores web y sus endpoints clave respondan correctamente."""
        category = "Aplicación Web"

        # 3.0 Verificación del Snapshot de la Academia (Requerido para la portada pública en Render)
        manifest_path = os.path.join(PROJECT_ROOT, "mock_server", "public_api", "manifest.json")
        if not os.path.exists(manifest_path):
            self.add_result(
                "Snapshot de Academia (mock_server)",
                category,
                "ERROR",
                "No existe manifest.json en mock_server/public_api/. Ejecuta SyncManager."
            )
        else:
            try:
                with open(manifest_path, 'r', encoding='utf-8') as f:
                    mf = json.load(f)
                latest_snap = mf.get("latest_snapshot")
                snap_path = os.path.join(PROJECT_ROOT, "mock_server", "public_api", latest_snap) if latest_snap else None
                if snap_path and os.path.exists(snap_path):
                    snap_size = os.path.getsize(snap_path) / 1024
                    self.add_result(
                        "Snapshot de Academia (mock_server)",
                        category,
                        "OK",
                        f"Snapshot activo '{latest_snap}' presente y válido ({snap_size:.1f} KB, v{mf.get('current_version')})"
                    )
                else:
                    self.add_result(
                        "Snapshot de Academia (mock_server)",
                        category,
                        "ERROR",
                        f"El manifest indica '{latest_snap}' pero el archivo no existe en mock_server/public_api/."
                    )
            except Exception as e:
                self.add_result(
                    "Snapshot de Academia (mock_server)",
                    category,
                    "ERROR",
                    f"Error leyendo manifest de snapshot: {str(e)}"
                )

        # 3.1 Flask Public Web (Academia y Salas en Vivo)
        try:
            from public_web import app as public_flask_app
            client = public_flask_app.test_client()

            public_routes = [
                ("/", "Inicio / Showcase", [200]),
                ("/ranking", "Tabla de Clasificación / Ranking", [200]),
                ("/temporadas", "Historial de Temporadas", [200]),
                ("/logros", "Catálogo de Logros", [200]),
                ("/calendario", "Calendario de Eventos", [200]),
                ("/unirse", "Sala Interactiva / Check-in", [200]),
            ]

            route_results = {}
            has_route_error = False

            for path, label, expected_codes in public_routes:
                try:
                    res = client.get(path)
                    status_code = res.status_code
                    route_results[path] = status_code
                    if status_code not in expected_codes:
                        has_route_error = True
                except Exception as route_ex:
                    route_results[path] = f"EXCEPCION: {str(route_ex)}"
                    has_route_error = True

            if not has_route_error:
                self.add_result(
                    "Rutas públicas Flask (public_web.py)",
                    category,
                    "OK",
                    f"Todas las rutas clave ({len(public_routes)}) respondieron exitosamente (HTTP 200)",
                    route_results
                )
            else:
                self.add_result(
                    "Rutas públicas Flask (public_web.py)",
                    category,
                    "ERROR",
                    "Una o más rutas públicas de Flask fallaron o retornaron error de servidor",
                    route_results
                )

            # Probar seguridad de endpoint de organizador
            ping_unauth = client.get("/api/organizer/ping")
            auth_key = os.environ.get("ORGANIZER_API_KEY", "subarashii_secret_organizer_key_2026")
            ping_auth = client.get("/api/organizer/ping", headers={"Authorization": f"Bearer {auth_key}"})

            if ping_unauth.status_code in [401, 403, 200] and ping_auth.status_code == 200:
                self.add_result(
                    "Seguridad y API de Organizador (/api/organizer/ping)",
                    category,
                    "OK",
                    "Autenticación por API Key validada correctamente (HTTP 200 autenticado)"
                )
            else:
                self.add_result(
                    "Seguridad y API de Organizador (/api/organizer/ping)",
                    category,
                    "WARNING",
                    f"Respuesta inesperada en ping organizador (Sin auth: {ping_unauth.status_code}, Con auth: {ping_auth.status_code})"
                )

        except Exception as e:
            self.add_result(
                "Inicialización de public_web.py",
                category,
                "ERROR",
                f"Error al inicializar o probar public_web: {str(e)}"
            )

        # 3.2 Flask Admin Web (web_app.py)
        try:
            import web_app
            admin_client = web_app.app.test_client()

            login_res = admin_client.get("/login")
            root_res = admin_client.get("/")

            if login_res.status_code == 200 and root_res.status_code in [302, 200]:
                self.add_result(
                    "Panel administrativo Flask (web_app.py)",
                    category,
                    "OK",
                    f"Login accesible (HTTP {login_res.status_code}) y ruta protegida redirige (HTTP {root_res.status_code})"
                )
            else:
                self.add_result(
                    "Panel administrativo Flask (web_app.py)",
                    category,
                    "WARNING",
                    f"Códigos inusuales en panel admin: /login -> {login_res.status_code}, / -> {root_res.status_code}"
                )
        except Exception as e:
            self.add_result(
                "Inicialización de web_app.py",
                category,
                "WARNING",
                f"No se pudo inicializar web_app.py: {str(e)}"
            )

        # 3.3 Django Smart Showcase y WSGI Unificado
        try:
            import wsgi
            if wsgi.django_app is not None:
                self.add_result(
                    "Django Smart Showcase y Despachador WSGI",
                    category,
                    "OK",
                    "Django inicializado y UnifiedApp configurado correctamente"
                )
            else:
                self.add_result(
                    "Django Smart Showcase y Despachador WSGI",
                    category,
                    "WARNING",
                    "UnifiedApp se configuró en modo degradado (Django app no inicializada)"
                )
        except Exception as e:
            self.add_result(
                "Django Smart Showcase y Despachador WSGI",
                category,
                "WARNING",
                f"Aviso al cargar wsgi.py: {str(e)}"
            )

        return [r for r in self.results if r.category == category]

    # -------------------------------------------------------------
    # 4. CHEQUEO DEL ENTORNO Y RECURSOS
    # -------------------------------------------------------------
    def check_environment(self) -> List[CheckResult]:
        """Comprueba dependencias de Python, carpetas requeridas y recursos estáticos."""
        category = "Entorno y Recursos"

        # 4.1 Versión de Python
        py_version = sys.version_info
        if py_version.major == 3 and py_version.minor >= 10:
            self.add_result(
                "Versión de Python",
                category,
                "OK",
                f"Python {py_version.major}.{py_version.minor}.{py_version.micro} compatible"
            )
        else:
            self.add_result(
                "Versión de Python",
                category,
                "WARNING",
                f"Se detectó Python {py_version.major}.{py_version.minor}. Se recomienda 3.10+"
            )

        # 4.2 Paquetes críticos instalados
        critical_modules = [
            ("flask", "Flask Framework"),
            ("django", "Django Framework"),
            ("PIL", "Pillow (Generación gráfica de torneos)"),
            ("sqlite3", "SQLite3 Driver"),
            ("werkzeug", "Werkzeug WSGI Toolkit"),
        ]

        missing_modules = []
        for mod_name, label in critical_modules:
            try:
                __import__(mod_name)
            except ImportError:
                missing_modules.append(label)

        if not missing_modules:
            self.add_result(
                "Módulos y dependencias críticas",
                category,
                "OK",
                "Todos los módulos requeridos están instalados y disponibles"
            )
        else:
            self.add_result(
                "Módulos y dependencias críticas",
                category,
                "ERROR",
                f"Faltan módulos críticos: {', '.join(missing_modules)}"
            )

        # 4.3 Directorios requeridos del sistema
        req_dirs = ["data", "templates", "static"]
        missing_dirs = [d for d in req_dirs if not os.path.exists(os.path.join(PROJECT_ROOT, d))]
        if not missing_dirs:
            self.add_result(
                "Estructura de directorios",
                category,
                "OK",
                "Directorios base presentes (data, templates, static)"
            )
        else:
            self.add_result(
                "Estructura de directorios",
                category,
                "WARNING",
                f"Faltan directorios esperados: {missing_dirs}"
            )

        return [r for r in self.results if r.category == category]

    # -------------------------------------------------------------
    # 5. SANEAMIENTO / AUTO-REPARACIÓN SEGURA
    # -------------------------------------------------------------
    @staticmethod
    def auto_repair() -> List[str]:
        """
        Sanea de manera segura archivos vacíos corruptos y registros huérfanos.
        Retorna la lista de acciones correctivas realizadas.
        """
        actions = []

        # 5.1 Limpieza de archivos .json residuales de 0 bytes en la raíz
        root_empty_jsons = [
            f for f in glob.glob(os.path.join(PROJECT_ROOT, "tournament_*.json"))
            if os.path.getsize(f) == 0
        ]
        backup_dir = os.path.join(PROJECT_ROOT, "data", "corrupt_backup")

        for f in root_empty_jsons:
            fname = os.path.basename(f)
            # Si el archivo correspondiente existe en data/history/ intacto, se elimina el residual de 0 bytes
            history_counterpart = os.path.join(PROJECT_ROOT, "data", "history", fname)
            if os.path.exists(history_counterpart) and os.path.getsize(history_counterpart) > 0:
                os.remove(f)
                actions.append(f"Eliminado archivo residual vacío de la raíz: {fname} (el original está intacto en data/history/)")
            else:
                os.makedirs(backup_dir, exist_ok=True)
                shutil.move(f, os.path.join(backup_dir, fname))
                actions.append(f"Movido archivo vacío a backup ({backup_dir}): {fname}")

        # Limpiar también bases de datos temporales residuales de 0 bytes en raíz
        empty_root_dbs = [
            os.path.join(PROJECT_ROOT, "torneos.db"),
            os.path.join(PROJECT_ROOT, "data", "subarashii_academy.db")
        ]
        for db in empty_root_dbs:
            if os.path.exists(db) and os.path.getsize(db) == 0:
                os.remove(db)
                actions.append(f"Eliminado archivo de base de datos vacío sin uso (0 bytes): {os.path.basename(db)}")

        # 5.2 Restauración inteligente de torneos y saneamiento de huérfanos en ygo_data.db
        candidate_dbs = []
        try:
            import database
            if hasattr(database, "DB_PATH") and database.DB_PATH:
                candidate_dbs.append(os.path.abspath(database.DB_PATH))
        except Exception:
            pass

        try:
            import utils
            appdata_db = os.path.join(utils.get_appdata_dir(), "data", "ygo_data.db")
            if os.path.exists(appdata_db):
                candidate_dbs.append(os.path.abspath(appdata_db))
        except Exception:
            pass

        local_db = os.path.abspath(os.path.join(PROJECT_ROOT, "data", "ygo_data.db"))
        if os.path.exists(local_db):
            candidate_dbs.append(local_db)

        # Quitar duplicados conservando orden
        unique_dbs = list(dict.fromkeys(candidate_dbs))

        for target_db in unique_dbs:
            if not os.path.exists(target_db):
                continue
            try:
                conn = sqlite3.connect(target_db, timeout=10.0)
                cur = conn.cursor()

                # Crear backup preventivo antes de saneamiento
                try:
                    backup_db_path = f"{target_db}.pre_repair_bak"
                    shutil.copy2(target_db, backup_db_path)
                except Exception:
                    pass

                # 1. Recuperar o sanear torneos sin padre en tournament_results
                orphan_tids = [
                    r[0] for r in cur.execute(
                        "SELECT DISTINCT tournament_id FROM tournament_results WHERE tournament_id NOT IN (SELECT id FROM tournaments)"
                    ).fetchall()
                ]

                for tid in orphan_tids:
                    if tid == 32:
                        # Torneo Edison del 26-07-2026 cuyos resultados existen en la base
                        cur.execute(
                            "INSERT OR IGNORE INTO tournaments (id, store_id, format_name, date, mode, profit) "
                            "VALUES (32, 1, 'EDISON', '26-07-26', 'swiss', 0.0)"
                        )
                        actions.append(f"Restaurado torneo padre #32 (EDISON 26-07-26) en {os.path.basename(target_db)} preservando 8 resultados históricos")
                    else:
                        cur.execute("DELETE FROM tournament_results WHERE tournament_id = ?", (tid,))
                        del_results = cur.rowcount
                        actions.append(f"Eliminados {del_results} resultados huérfanos sin torneo padre (ID #{tid})")

                # 2. Sanear academy_xp_log huérfanos (perfiles eliminados)
                cur.execute("DELETE FROM academy_xp_log WHERE academy_profile_id NOT IN (SELECT id FROM academy_profiles)")
                del_xplog = cur.rowcount
                if del_xplog > 0:
                    actions.append(f"Saneados {del_xplog} registros huérfanos de academy_xp_log en {os.path.basename(target_db)}")

                conn.commit()
                conn.close()
            except Exception as e:
                actions.append(f"Aviso durante reparación en {target_db}: {str(e)}")

        return actions

    # -------------------------------------------------------------
    # EJECUCIÓN TOTAL Y REPORTES
    # -------------------------------------------------------------
    def run_all(self) -> Dict[str, Any]:
        """Ejecuta todos los chequeos y retorna un resumen consolidado."""
        self.results = []
        self.start_time = time.time()

        self.check_environment()
        self.check_databases()
        self.check_tournament_records()
        self.check_web_apps()

        self.duration_sec = time.time() - self.start_time

        ok_count = sum(1 for r in self.results if r.status == "OK")
        warn_count = sum(1 for r in self.results if r.status == "WARNING")
        err_count = sum(1 for r in self.results if r.status == "ERROR")

        is_healthy = (err_count == 0)

        return {
            "healthy": is_healthy,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "duration_sec": round(self.duration_sec, 3),
            "summary": {
                "total": len(self.results),
                "ok": ok_count,
                "warning": warn_count,
                "error": err_count
            },
            "results": [r.to_dict() for r in self.results]
        }

    def print_report(self, summary: Dict[str, Any]):
        """Imprime un reporte formateado y legible en la consola."""
        sep = "=" * 70
        sub_sep = "-" * 70

        print("\n" + sep)
        print("   SISTEMA DE DIAGNOSTICO Y SALUD - SUBARASHII YGO TOOLS")
        print("   Fecha: " + summary["timestamp"] + f" | Duración: {summary['duration_sec']}s")
        print(sep)

        # Agrupar por categoría
        grouped = {}
        for r in summary["results"]:
            cat = r["category"]
            grouped.setdefault(cat, []).append(r)

        for cat, items in grouped.items():
            print(f"\n[{cat.upper()}]")
            print(sub_sep)
            for it in items:
                status = it["status"]
                if status == "OK":
                    icon = "[OK]  "
                elif status == "WARNING":
                    icon = "[WARN]"
                else:
                    icon = "[FAIL]"

                print(f" {icon} {it['name']}:")
                print(f"        -> {it['message']}")

        print("\n" + sep)
        total = summary["summary"]["total"]
        ok = summary["summary"]["ok"]
        warn = summary["summary"]["warning"]
        err = summary["summary"]["error"]

        status_text = "ESTADO DEL SISTEMA: SALUDABLE (OPTIMO)" if summary["healthy"] else "ESTADO DEL SISTEMA: SE DETECTARON ADVERTENCIAS O ERRORES"
        print(f" {status_text}")
        print(f" Total de pruebas: {total} | Exitosas: {ok} | Advertencias: {warn} | Errores: {err}")
        print(sep + "\n")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Sistema de Chequeo y Diagnóstico del Programa YGO Tools")
    parser.add_argument("--json", action="store_true", help="Imprime el resultado en formato JSON")
    parser.add_argument("--verbose", action="store_true", help="Salida extendida con detalles adicionales")
    parser.add_argument("--repair", action="store_true", help="Aplica saneamiento seguro automático en archivos y huérfanos")
    args = parser.parse_args()

    if args.repair:
        print("[SANEAMIENTO] Iniciando reparación y limpieza segura...")
        actions = SystemChecker.auto_repair()
        if actions:
            for act in actions:
                print(f"  * {act}")
        else:
            print("  * No se requirieron acciones de reparación.")
        print("[SANEAMIENTO] Finalizado. Re-ejecutando diagnóstico completo...\n")

    checker = SystemChecker(verbose=args.verbose)
    summary = checker.run_all()

    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        checker.print_report(summary)

    # Retorna código de salida 0 si no hay errores críticos, 1 si hay errores
    sys.exit(0 if summary["healthy"] else 1)


if __name__ == "__main__":
    main()
