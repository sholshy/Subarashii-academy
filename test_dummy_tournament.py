import os
os.environ["DATABASE_PATH"] = os.path.abspath("test_dummy.db")
import unittest
import json
from unittest.mock import MagicMock

from tournament_manager import TournamentManager, Player
from tournament_room_manager import TournamentRoomManager
from dummy_tournament_manager import DummyTournamentEngine, is_bot_player, DUMMY_BOTS_DATA
from public_web import app

class TestDummyTournamentFlow(unittest.TestCase):
    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True

        # Mock UI
        self.mock_ui = MagicMock()
        self.mock_ui.manager = TournamentManager()
        self.mock_ui.name_entry.get.return_value = "TestOrganizador"
        self.mock_ui.id_entry.get.return_value = "12345678"
        self.mock_ui.date_var.get.return_value = "14-11-2026"
        self.mock_ui.format_var.get.return_value = "EDISON"
        self.mock_ui.remote_sync.enabled = False
        self.mock_ui.is_dummy_tournament = False
        self.mock_ui._dummy_drop_simulated = False
        self.mock_ui.active_room_code = None

    def test_setup_dummy_tournament(self):
        """Verifica la configuración inicial del torneo de prueba."""
        room_code = DummyTournamentEngine.setup_dummy_tournament(self.mock_ui, notify=False)
        self.assertIsNotNone(room_code)
        self.assertTrue(self.mock_ui.is_dummy_tournament)

        # 8 jugadores (1 humano + 7 bots)
        self.assertEqual(len(self.mock_ui.manager.players), 8)
        human = self.mock_ui.manager.players[0]
        self.assertEqual(human.name, "TestOrganizador")
        self.assertTrue(human.paid)

        bots = self.mock_ui.manager.players[1:]
        self.assertEqual(len(bots), 7)
        for b in bots:
            self.assertTrue(is_bot_player(b.name))
            self.assertTrue(b.paid)

        # Verificar en sala interactiva
        trm = TournamentRoomManager()
        room = trm.get_room_by_code(room_code)
        self.assertIsNotNone(room)
        self.assertEqual(room['status'], 'RUNNING')

        room_players = trm.get_room_players(room_code)
        self.assertEqual(len(room_players), 8)

    def test_simulate_bot_reports_and_drop(self):
        """Verifica reportes variables de bots y el retiro (drop) voluntario."""
        room_code = DummyTournamentEngine.setup_dummy_tournament(self.mock_ui, notify=False)
        self.assertEqual(self.mock_ui.manager.current_round, 1)

        # Simular reportes
        simulated = DummyTournamentEngine.simulate_bot_reports(self.mock_ui)
        self.assertGreater(simulated, 0)

        # Simular Drop
        dropped_bot = DummyTournamentEngine.simulate_bot_drop(self.mock_ui, notify=False)
        self.assertIsNotNone(dropped_bot)
        self.assertTrue(is_bot_player(dropped_bot))

        # Verificar que el bot quedó inactivo en el manager
        player_obj = next(p for p in self.mock_ui.manager.players if p.name == dropped_bot)
        self.assertFalse(player_obj.active)

        # Verificar que el drop quedó registrado en la sala
        trm = TournamentRoomManager()
        dropped = trm.get_room_dropped_players(room_code)
        dropped_names = [d['player_name'] for d in dropped]
        self.assertIn(dropped_bot, dropped_names)

    def test_finish_dummy_and_web_results_page(self):
        """Verifica la finalización y la visualización en la página web dedicada."""
        room_code = DummyTournamentEngine.setup_dummy_tournament(self.mock_ui, notify=False)

        # Reportar todos los partidos de ronda 1
        for m in self.mock_ui.manager.get_current_matches():
            if not m.reported:
                m.report("2-0")
        self.mock_ui.manager.recalculate_all_player_stats()

        # Finalizar el torneo dummy
        results_url = DummyTournamentEngine.finish_dummy_tournament(self.mock_ui, notify=False)
        self.assertIn(f"/torneo-prueba/{room_code}", results_url)

        # Consultar la página web de resultados
        response = self.app.get(f'/torneo-prueba/{room_code}')
        self.assertEqual(response.status_code, 200)
        html = response.data.decode('utf-8')

        self.assertIn("RESULTADOS TORNEO DE PRUEBA", html)
        self.assertIn(room_code, html)
        self.assertIn("TABLA FINAL DE POSICIONES", html)
        self.assertIn("BOT", html)
        self.assertIn("HISTORIAL DE DUELOS POR RONDA", html)

if __name__ == '__main__':
    unittest.main()
