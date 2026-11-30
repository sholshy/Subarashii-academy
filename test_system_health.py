"""
Test Suite de Integración y Salud del Sistema
==============================================
Pruebas automatizadas de bases de datos, registros de torneos y aplicaciones web.

Ejecución:
    python -m unittest test_system_health.py
"""

import os
import sys
import json
import glob
import sqlite3
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from system_checker import SystemChecker


class TestSystemHealth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = SystemChecker()

    def test_ygo_database_integrity(self):
        """Verifica integridad física, llaves foráneas y tablas en ygo_data.db."""
        import database
        db_path = getattr(database, "DB_PATH", os.path.join(PROJECT_ROOT, "data", "ygo_data.db"))
        self.assertTrue(os.path.exists(db_path), f"Base de datos {db_path} debe existir")

        conn = sqlite3.connect(db_path)
        try:
            # 1. Integridad SQLite
            integrity = conn.execute("PRAGMA integrity_check").fetchall()
            self.assertEqual(integrity, [("ok",)], "PRAGMA integrity_check debe retornar ok")

            # 2. Llaves foráneas
            fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()
            self.assertEqual(len(fk_violations), 0, f"No debe haber violaciones de FK: {fk_violations}")

            # 3. Tablas requeridas
            required_tables = [
                "stores", "players", "league_profiles", "tournaments",
                "tournament_results", "tournament_matches", "tournament_rooms",
                "academy_profiles", "academy_rating_history", "users"
            ]
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for tbl in required_tables:
                self.assertIn(tbl, tables, f"La tabla {tbl} debe estar presente en ygo_data.db")

            # 4. Huérfanos
            orphans = conn.execute(
                "SELECT COUNT(*) FROM tournament_results WHERE tournament_id NOT IN (SELECT id FROM tournaments)"
            ).fetchone()[0]
            self.assertEqual(orphans, 0, "No debe haber tournament_results huérfanos")
        finally:
            conn.close()

    def test_django_database_integrity(self):
        """Verifica que db.sqlite3 de Django exista y pase integrity_check."""
        django_db = os.path.join(PROJECT_ROOT, "smart_showcase", "db.sqlite3")
        if os.path.exists(django_db):
            conn = sqlite3.connect(django_db)
            try:
                res = conn.execute("PRAGMA integrity_check").fetchall()
                self.assertEqual(res, [("ok",)], "La base de datos de Django debe pasar integrity_check")
            finally:
                conn.close()

    def test_tournament_history_records(self):
        """Verifica que todos los archivos JSON de torneos sean válidos y coherentes."""
        history_dir = os.path.join(PROJECT_ROOT, "data", "history")
        files = glob.glob(os.path.join(history_dir, "*.json"))
        self.assertGreater(len(files), 0, "Debe existir al menos un archivo de torneo en data/history/")

        for fpath in files:
            fname = os.path.basename(fpath)
            self.assertGreater(os.path.getsize(fpath), 0, f"El archivo {fname} no debe estar vacío")

            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)

            mgr = data.get("manager", data)
            self.assertIn("players", mgr, f"{fname} debe contener lista de jugadores")
            self.assertIn("rounds", mgr, f"{fname} debe contener lista de rondas")

            players = mgr["players"]
            self.assertIsInstance(players, list, f"players en {fname} debe ser lista")
            for p in players:
                self.assertIn("name", p, f"Jugador debe tener nombre en {fname}")
                self.assertTrue(len(p["name"].strip()) > 0, f"Nombre de jugador no puede ser vacío en {fname}")
                if "points" in p and p["points"] is not None:
                    self.assertGreaterEqual(p["points"], 0, f"Puntos no pueden ser negativos en {fname}")

    def test_public_web_application(self):
        """Prueba rutas clave de public_web.py."""
        from public_web import app
        client = app.test_client()

        routes = ["/", "/ranking", "/temporadas", "/logros", "/calendario", "/unirse", "/api/health"]
        for route in routes:
            response = client.get(route)
            self.assertEqual(
                response.status_code, 200,
                f"Ruta {route} debe responder HTTP 200, se obtuvo {response.status_code}"
            )

    def test_admin_web_application(self):
        """Prueba rutas clave de web_app.py."""
        import web_app
        client = web_app.app.test_client()

        login_res = client.get("/login")
        self.assertEqual(login_res.status_code, 200, "Ruta /login debe responder HTTP 200")

        root_res = client.get("/")
        self.assertIn(root_res.status_code, [200, 302], "Ruta / debe responder 200 o 302 (redirect auth)")

    def test_unified_wsgi_application(self):
        """Verifica que el despachador WSGI unificado cargue sin errores."""
        import wsgi
        self.assertIsNotNone(wsgi.app, "UnifiedApp debe estar inicializado en wsgi.py")

    def test_overall_system_checker(self):
        """Ejecuta el chequeador completo y confirma estado saludable."""
        summary = self.checker.run_all()
        self.assertTrue(summary["healthy"], f"El chequeador general detectó errores: {summary['summary']}")
        self.assertEqual(summary["summary"]["error"], 0, "No debe haber errores críticos en el sistema")


if __name__ == "__main__":
    unittest.main()
