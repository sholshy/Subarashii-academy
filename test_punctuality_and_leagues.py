import os
import tempfile
import unittest
from datetime import datetime, timezone


class TestPunctualityAndLeagues(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_punctuality.db")
        import database
        self._orig_db_path = database.DB_PATH
        database.DB_PATH = self.db_path
        database.init_db()
        conn = database.get_connection()
        conn.execute("INSERT INTO stores (name, is_active) VALUES ('Subarashii Test', 1)")
        conn.commit()
        conn.close()

    def tearDown(self):
        import database
        database.DB_PATH = self._orig_db_path
        try:
            self.tmp_dir.cleanup()
        except Exception:
            pass

    def _local_to_utc_iso(self, y, m, d, hh, mm, ss=0):
        local_dt = datetime(y, m, d, hh, mm, ss).astimezone()
        utc_dt = local_dt.astimezone(timezone.utc)
        return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    def test_is_checkin_punctual_tolerance(self):
        from utils import is_checkin_punctual

        # GOAT 13:30 con 5 min de tolerancia (hasta 13:35:59)
        self.assertTrue(is_checkin_punctual(self._local_to_utc_iso(2027, 1, 17, 13, 0, 0), "2027-01-17", "13:30"))
        self.assertTrue(is_checkin_punctual(self._local_to_utc_iso(2027, 1, 17, 13, 30, 0), "17-01-2027", "13:30"))
        self.assertTrue(is_checkin_punctual(self._local_to_utc_iso(2027, 1, 17, 13, 35, 0), "17-01-27", "13:30"))
        self.assertTrue(is_checkin_punctual(self._local_to_utc_iso(2027, 1, 17, 13, 35, 59), "2027-01-17", "13:30"))
        self.assertFalse(is_checkin_punctual(self._local_to_utc_iso(2027, 1, 17, 13, 36, 0), "2027-01-17", "13:30"))

        # EDISON 16:00 con 5 min de tolerancia (hasta 16:05:59)
        self.assertTrue(is_checkin_punctual(self._local_to_utc_iso(2027, 1, 10, 16, 4, 30), "2027-01-10", "16:00"))
        self.assertFalse(is_checkin_punctual(self._local_to_utc_iso(2027, 1, 10, 16, 6, 0), "2027-01-10", "16:00"))

        # Sin check-in QR -> nunca puntual
        self.assertFalse(is_checkin_punctual(None, "2027-01-17", "13:30"))
        self.assertFalse(is_checkin_punctual("", "2027-01-17", "13:30"))

    def test_room_checkin_preserves_earliest_timestamp(self):
        from tournament_room_manager import TournamentRoomManager

        trm = TournamentRoomManager()
        room = trm.create_or_get_room(title="GOAT Fecha 1", format_name="GOAT")
        early_ts = self._local_to_utc_iso(2027, 1, 17, 13, 25, 0)
        late_ts = self._local_to_utc_iso(2027, 1, 17, 13, 45, 0)

        ok, _ = trm.register_player(room['room_code'], "Yugi Muto", session_token="tok1", checked_in_at=early_ts)
        self.assertTrue(ok)
        # Re-sync con timestamp posterior no debe sobreescribir el check-in temprano
        trm.register_player(room['room_code'], "Yugi Muto", session_token="tok1", checked_in_at=late_ts)

        players = trm.get_room_players(room['room_code'])
        self.assertEqual(len(players), 1)
        self.assertEqual(players[0]['checked_in_at'], early_ts)

    def test_league_scoring_and_graphics_with_punctuality(self):
        from league_manager import LeagueManager
        from league_graphics import generate_top8_standings, generate_trend_chart

        lm = LeagueManager(current_format="GOAT")
        lm.export_tournament_results("17-01-27", [
            {"name": "Seto Kaiba", "match_pts": 9, "placement_points": 10, "punctual": True},
            {"name": "Joey Wheeler", "match_pts": 6, "placement_points": 5, "punctual": False},
            {"name": "Jaden Yuki", "match_pts": 6, "placement_points": 5, "punctual": True},
        ])

        kaiba = lm.get_player("Seto Kaiba")
        joey = lm.get_player("Joey Wheeler")
        jaden = lm.get_player("Jaden Yuki")

        self.assertEqual(kaiba.get_points_composition(), (10, 5, 0, 0, 1))
        self.assertEqual(kaiba.get_total_points(), 16)
        self.assertEqual(kaiba.get_total_points(include_punctuality=False), 15)

        self.assertEqual(jaden.get_points_composition(), (5, 5, 0, 0, 1))
        self.assertEqual(jaden.get_total_points(), 11)
        self.assertEqual(joey.get_points_composition(), (5, 5, 0, 0, 0))
        self.assertEqual(joey.get_total_points(), 10)

        ranked = lm.get_ranked_standings()
        self.assertEqual([(r, p.name) for r, p in ranked], [(1, "Seto Kaiba"), (2, "Jaden Yuki"), (3, "Joey Wheeler")])

        # Sin puntualidad, Jaden y Joey empatan en #2 con 10 pts
        ranked_no_punct = lm.get_ranked_standings(include_punctuality=False)
        self.assertEqual([r for r, _ in ranked_no_punct], [1, 2, 2])

        # Verificar que las gráficas se generan sin errores
        img_top8 = generate_top8_standings(lm, include_punctuality=True)
        img_trend = generate_trend_chart(lm, include_punctuality=True)
        self.assertEqual(img_top8.size, (1080, 1080))
        self.assertEqual(img_trend.size, (1080, 1080))

    def test_schedule_league_cycle_with_exclusions_and_stop_sync(self):
        from calendar_manager import CalendarManager
        import database

        cm = CalendarManager()
        goat = cm.schedule_league_cycle(
            league_name="Liga GOAT 2027",
            format_name="GOAT",
            start_date="2027-01-03",
            end_date="2027-02-28",
            exclude_dates=["2027-01-03", "2027-01-10"],
            time="13:30",
            entry_fee=3000.0,
        )
        edison = cm.schedule_league_cycle(
            league_name="Liga EDISON 2027",
            format_name="EDISON",
            start_date="2027-01-03",
            end_date="2027-02-28",
            exclude_dates=["2027-01-03"],
            time="16:00",
            entry_fee=3000.0,
        )

        self.assertEqual(goat["total_stops"], 7)
        self.assertEqual([s["date"] for s in goat["stops"]], [
            "2027-01-17", "2027-01-24", "2027-01-31",
            "2027-02-07", "2027-02-14", "2027-02-21", "2027-02-28"
        ])
        self.assertEqual(edison["total_stops"], 8)
        self.assertEqual([s["date"] for s in edison["stops"]], [
            "2027-01-10", "2027-01-17", "2027-01-24", "2027-01-31",
            "2027-02-07", "2027-02-14", "2027-02-21", "2027-02-28"
        ])

        # Verificar que update_scheduled_status actualiza también league_stops
        first_sched_id = edison["stops"][0]["scheduled_id"]
        cm.update_scheduled_status(first_sched_id, "FINALIZADO", tournament_id=None)
        conn = database.get_connection()
        stop_row = conn.execute("SELECT status FROM league_stops WHERE scheduled_tournament_id = ?", (first_sched_id,)).fetchone()
        conn.close()
        self.assertEqual(stop_row["status"], "FINALIZADO")


if __name__ == "__main__":
    unittest.main()
