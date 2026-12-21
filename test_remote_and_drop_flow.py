import unittest
import json
import os
from public_web import app
from tournament_room_manager import TournamentRoomManager
from remote_sync_client import RemoteSyncClient

class TestRemoteAndDropFlow(unittest.TestCase):
    def setUp(self):
        self.app = app.test_client()
        self.trm = TournamentRoomManager()
        self.room_code = "TESTDROP"
        self.trm.create_or_get_room(title="Torneo Test Drops & Hosting", format_name="EDISON", room_code=self.room_code)

    def test_drop_flow_and_rules(self):
        # 1. Registrar a dos jugadores en la sala
        ok1, res1 = self.trm.register_player(self.room_code, "Yugi Muto", session_token="tok_yugi_123")
        self.assertTrue(ok1)
        ok2, res2 = self.trm.register_player(self.room_code, "Seto Kaiba", session_token="tok_kaiba_456")
        self.assertTrue(ok2)

        # 2. Intentar dropear sin credenciales (debe fallar 400)
        resp_bad = self.app.post(f'/api/room/{self.room_code}/drop', json={})
        self.assertEqual(resp_bad.status_code, 400)

        # 3. Yugi solicita Drop con credenciales válidas
        drop_payload = {
            "player_name": "Yugi Muto",
            "session_token": "tok_yugi_123",
            "round_num": 1
        }
        resp_drop = self.app.post(f'/api/room/{self.room_code}/drop', json=drop_payload)
        self.assertEqual(resp_drop.status_code, 200)
        data = resp_drop.get_json()
        self.assertTrue(data['success'])
        self.assertIn("retirado", data['message'].lower())

        # 4. Verificar que aparezca en la lista de jugadores dropeados de la sala
        drops = self.trm.get_room_dropped_players(self.room_code)
        dropped_names = [d['player_name'] for d in drops]
        self.assertIn("Yugi Muto", dropped_names)

        # 5. Endpoint público de status de la sala debe incluir los drops
        resp_status = self.app.get(f'/api/room/{self.room_code}/status')
        self.assertEqual(resp_status.status_code, 200)
        status_data = resp_status.get_json()['data']
        self.assertIn("dropped_players", status_data)
        status_dropped_names = [d['player_name'] for d in status_data['dropped_players']]
        self.assertIn("Yugi Muto", status_dropped_names)

    def test_organizer_authentication_security(self):
        # 1. Ping sin autenticación -> debe dar 401
        resp_unauth = self.app.get('/api/organizer/ping')
        self.assertEqual(resp_unauth.status_code, 401)

        # 2. Ping con token incorrecto -> debe dar 401
        headers_bad = {"Authorization": "Bearer clave_totalmente_falsa"}
        resp_bad_token = self.app.get('/api/organizer/ping', headers=headers_bad)
        self.assertEqual(resp_bad_token.status_code, 401)

        # 3. Ping con token correcto de organizador -> debe dar 200
        correct_token = os.environ.get("ORGANIZER_API_KEY", "subarashii_secret_organizer_key_2026")
        headers_good = {"Authorization": f"Bearer {correct_token}"}
        resp_good = self.app.get('/api/organizer/ping', headers=headers_good)
        self.assertEqual(resp_good.status_code, 200)
        ping_data = resp_good.get_json()
        self.assertTrue(ping_data['success'])

        # 4. Sincronización de sala autenticada
        sync_payload = {
            "type": "room_sync",
            "room_code": self.room_code,
            "title": "Torneo Sincronizado",
            "current_round": 2,
            "pairings": [{"table": 1, "p1": "Kaiba", "p2": "Joey"}],
            "standings": [{"rank": 1, "name": "Kaiba", "points": 3}]
        }
        resp_sync = self.app.post('/api/organizer/sync', json=sync_payload, headers=headers_good)
        self.assertEqual(resp_sync.status_code, 200)

        # 5. Consulta de eventos de sala autenticada
        resp_events = self.app.get(f'/api/organizer/events/{self.room_code}', headers=headers_good)
        self.assertEqual(resp_events.status_code, 200)
        events_data = resp_events.get_json()
        self.assertTrue(events_data['success'])
        self.assertEqual(events_data['room_code'], self.room_code)

    def test_qr_join_routes_and_missing_room_ux(self):
        qr_code = "QRTEST1"
        self.trm.create_or_get_room(title="Torneo QR Check-in", format_name="EDISON", room_code=qr_code)
        self.trm.update_room_status(qr_code, status="LOBBY", current_round=0)

        # 1. Acceso normal, con slash final y con prefijo # debe abrir la sala directamente
        for path in (
            f'/unirse/{qr_code}',
            f'/unirse/{qr_code}/',
            f'/unirse/%23{qr_code}',
        ):
            resp = self.app.get(path)
            self.assertEqual(resp.status_code, 200)
            html = resp.get_data(as_text=True)
            self.assertIn(f'#{qr_code}', html)
            self.assertIn('REGISTRO RÁPIDO AL TORNEO', html)

        # 2. Sala inexistente debe informar claramente y ofrecer reintento / sala activa
        resp_missing = self.app.get('/unirse/NOEXISTE99')
        self.assertEqual(resp_missing.status_code, 200)
        html_missing = resp_missing.get_data(as_text=True)
        self.assertIn('SALA #NOEXISTE99 NO DISPONIBLE TODAVÍA', html_missing)
        self.assertIn('/api/room/', html_missing)

        # 3. get_active_rooms disponible para panel del organizador
        active_rooms = self.trm.get_active_rooms()
        self.assertTrue(any(r['room_code'] == qr_code for r in active_rooms))

    def test_remote_sync_cold_start_retry_and_404_detection(self):
        from unittest.mock import patch, MagicMock
        import requests

        client = RemoteSyncClient()
        client.enabled = True
        client.remote_url = "https://example.test"

        # Simular Timeout en intento 1, 503 en intento 2, 200 OK en intento 3
        resp_503 = MagicMock(status_code=503, text="Service Unavailable")
        resp_200 = MagicMock(status_code=200, text='{"success": true}')

        with patch('remote_sync_client.time.sleep', return_value=None), \
             patch('remote_sync_client.requests.post', side_effect=[requests.exceptions.Timeout("cold start"), resp_503, resp_200]) as mock_post:
            ok, msg = client.sync_room_state(
                room_code="#4821",
                title="Torneo Test",
                current_round=0,
                pairings=[],
                standings=[],
                timer_info={},
                status="LOBBY",
                format_name="EDISON"
            )
            self.assertTrue(ok)
            self.assertEqual(mock_post.call_count, 3)
            self.assertEqual(mock_post.call_args.kwargs['json']['room_code'], '4821')

        # Simular 404 en fetch_room_events para habilitar auto-curación
        resp_404 = MagicMock(status_code=404)
        with patch('remote_sync_client.requests.get', return_value=resp_404):
            ok, data = client.fetch_room_events("4821")
            self.assertFalse(ok)
            self.assertTrue(data.get("not_found"))
            self.assertEqual(data.get("status_code"), 404)

if __name__ == '__main__':
    unittest.main()
