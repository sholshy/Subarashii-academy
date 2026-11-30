import random
import time
import json
import webbrowser
import threading
from typing import Dict, Any, List, Optional
from datetime import datetime

DUMMY_BOTS_DATA = [
    {"name": "Joey Wheeler [BOT]", "deck": "Red-Eyes Burn", "konami_id": "90000001", "dorm": "Slifer Red"},
    {"name": "Seto Kaiba [BOT]", "deck": "Blue-Eyes Control", "konami_id": "90000002", "dorm": "Obelisk Blue"},
    {"name": "Yugi Muto [BOT]", "deck": "Dark Magician Beat", "konami_id": "90000003", "dorm": "Slifer Red"},
    {"name": "Zane Truesdale [BOT]", "deck": "Cyber Dragon OTK", "konami_id": "90000004", "dorm": "Obelisk Blue"},
    {"name": "Aster Phoenix [BOT]", "deck": "Destiny HERO TeleDAD", "konami_id": "90000005", "dorm": "Ra Yellow"},
    {"name": "Chazz Princeton [BOT]", "deck": "Armed Dragon / Ojama", "konami_id": "90000006", "dorm": "Obelisk Blue"},
    {"name": "Jaden Yuki [BOT]", "deck": "Elemental HERO Fusion", "konami_id": "90000007", "dorm": "Slifer Red"},
]

def is_bot_player(name: str) -> bool:
    if not name:
        return False
    clean = name.strip()
    return "[BOT]" in clean or clean.startswith("Bot_")

class DummyTournamentEngine:
    """
    Motor de simulación y testing de torneos virtuales (Sandbox).
    Permite validar todo el flujo de inscripciones, salas web interactivas,
    cartel QR, reportes móviles variables, drops y standings finales
    sin contaminar la base de datos de la academia oficial ni el ranking ELO.
    """

    @staticmethod
    def setup_dummy_tournament(ui, notify: bool = True) -> str:
        """
        Configura e inicia un torneo de prueba:
        - 1 Jugador humano (el usuario) + 7 Bots virtuales (Total: 8).
        - Sala web interactiva creada y sincronizada.
        - Modal de cartel QR listo.
        - Abre la web automáticamente.
        """
        from tournament_manager import Player
        from tournament_room_manager import TournamentRoomManager
        import custom_alerts as messagebox

        trm = TournamentRoomManager()

        # 1. Identificar o crear al jugador humano
        human_player = None
        for p in ui.manager.players:
            if not is_bot_player(p.name):
                human_player = p
                break

        if not human_player:
            entered_name = ui.name_entry.get().strip() if hasattr(ui, 'name_entry') else ""
            h_name = entered_name if entered_name else "Duelista (Tú)"
            h_id = ui.id_entry.get().strip() if hasattr(ui, 'id_entry') else ""
            human_player = Player(h_name, konami_id=h_id)

        human_player.paid = True
        human_player.invited = False

        # 2. Reemplazar lista de jugadores con: 1 Humano + 7 Bots
        ui.manager.players = [human_player]
        for bot_info in DUMMY_BOTS_DATA:
            bot = Player(bot_info["name"], konami_id=bot_info["konami_id"])
            bot.paid = True
            bot.invited = False
            bot.deck_archetype = bot_info["deck"]
            ui.manager.players.append(bot)

        if hasattr(ui, 'update_player_list'):
            ui.update_player_list()

        # 3. Crear sala de torneo interactiva dedicada
        date_str = ui.date_var.get() if hasattr(ui, 'date_var') else datetime.now().strftime("%d-%m-%Y")
        fmt = ui.format_var.get() if hasattr(ui, 'format_var') else "EDISON"
        title = f"[TEST] Torneo {fmt} ({date_str})"

        room = trm.create_or_get_room(title=title, format_name=fmt, scheduled_id=None)
        ui.active_room_code = room['room_code']
        room_code = room['room_code']

        # 4. Registrar a todos los 8 jugadores en la sala interactiva (check-ins)
        trm.register_player(
            room_code=room_code,
            player_name=human_player.name,
            konami_id=getattr(human_player, 'konami_id', '') or '',
            deck_archetype="Custom Deck (Tú)",
            session_token=f"user_human_{room_code}"
        )
        for bot_info in DUMMY_BOTS_DATA:
            trm.register_player(
                room_code=room_code,
                player_name=bot_info["name"],
                konami_id=bot_info["konami_id"],
                deck_archetype=bot_info["deck"],
                session_token=f"bot_token_{bot_info['konami_id']}"
            )

        # 5. Iniciar torneo en modo Suizo a 3 rondas (ideal para 8 jugadores)
        ui.is_dummy_tournament = True
        round_minutes = 40
        ui.round_minutes = round_minutes
        ui.time_left = round_minutes * 60
        ui.manager.start_tournament(mode="swiss", format_name=fmt, total_rounds_override=3)
        if hasattr(ui, 'stop_timer'):
            ui.stop_timer()

        # 6. Sincronizar sala con estado inicial
        trm.update_room_status(room_code, status="RUNNING", current_round=1)
        if hasattr(ui, 'sync_active_room'):
            ui.sync_active_room(status="RUNNING")

        # 7. Lanzar navegador hacia la sala en vivo si está habilitado
        if notify:
            web_url = DummyTournamentEngine.get_effective_web_url(ui, room_code)
            threading.Timer(1.2, lambda: webbrowser.open(web_url)).start()
            if hasattr(ui, 'open_qr_checkin_window'):
                ui.after(300, ui.open_qr_checkin_window)

        # 8. Mostrar round view
        if hasattr(ui, 'show_round_view'):
            ui.show_round_view()

        # 9. Notificar al usuario con diálogo amigable
        if notify:
            try:
                messagebox.showinfo(
                    "🧪 Torneo de Prueba Iniciado",
                    f"¡Torneo de prueba iniciado con éxito!\n\n"
                    f"• Sala Web: {room_code}\n"
                    f"• Duelistas: 7 Bots Virtuales + {human_player.name} (Total: 8).\n"
                    f"• Se ha abierto la sala web en vivo y el cartel QR.\n"
                    f"• Los bots simularán reportes con resultados variables.\n"
                    f"• En la Ronda 2, un bot perdedor simulará un retiro voluntario (Drop).\n"
                    f"• Al finalizar, tendrás un enlace dedicado para ver los resultados finales sin afectar la academia oficial."
                )
            except Exception:
                pass

        # Programar auto-simulación de la Ronda 1 tras 4 segundos si tiene event loop
        if notify and hasattr(ui, 'after'):
            ui.after(4500, lambda: DummyTournamentEngine.auto_simulate_round_if_enabled(ui))

        return room_code

    @staticmethod
    def get_effective_web_url(ui, room_code: str, is_results: bool = False) -> str:
        """Determina la URL a abrir para la sala o resultados de prueba."""
        base_url = "http://localhost:8000"
        if getattr(ui, 'remote_sync', None) and ui.remote_sync.enabled and ui.remote_sync.remote_url:
            base_url = ui.remote_sync.remote_url.rstrip("/")
        path = f"/torneo-prueba/{room_code}" if is_results else f"/sala/{room_code}"
        return f"{base_url}{path}"

    @staticmethod
    def auto_simulate_round_if_enabled(ui):
        """Simulación automática progresiva de la ronda activa de bots."""
        if not getattr(ui, 'is_dummy_tournament', False):
            return
        if not hasattr(ui, 'manager') or ui.manager.status != "running":
            return
        DummyTournamentEngine.simulate_bot_reports(ui)

        # Si estamos en la ronda 2 y aún no se ha ejecutado el drop de prueba
        if ui.manager.current_round == 2 and not getattr(ui, '_dummy_drop_simulated', False):
            ui.after(2000, lambda: DummyTournamentEngine.simulate_bot_drop(ui))

    @staticmethod
    def simulate_bot_reports(ui) -> int:
        """
        Simula reportes realistas y variables para todos los duelos de bots:
        - Resultados ponderados: 2-0 (35%), 2-1 (30%), 1-2 (20%), 0-2 (10%), 1-1 (5%).
        - Si el usuario juega contra un bot y el usuario ya reportó en la web, el bot auto-confirma.
        """
        from tournament_room_manager import TournamentRoomManager
        trm = TournamentRoomManager()
        room_code = getattr(ui, 'active_room_code', None)
        curr_round = ui.manager.current_round
        matches = ui.manager.get_current_matches()
        simulated_count = 0

        score_choices = ["2-0", "2-1", "1-2", "0-2", "1-1"]
        score_weights = [35, 30, 20, 10, 5]

        for table_idx, m in enumerate(matches, 1):
            p1_name = m.p1.name if m.p1 else "BYE"
            p2_name = m.p2.name if m.p2 else "BYE"

            p1_is_bot = is_bot_player(p1_name)
            p2_is_bot = is_bot_player(p2_name)

            # Caso 1: Bot vs Bot (ambos virtuales)
            if p1_is_bot and p2_is_bot and not m.reported:
                score = random.choices(score_choices, weights=score_weights, k=1)[0]
                s1, s2 = map(int, score.split("-"))

                # Registrar y confirmar en la sala web para que se refleje de inmediato
                if room_code:
                    trm.submit_match_report(
                        room_code=room_code,
                        round_num=curr_round,
                        table_num=table_idx,
                        reporter_name=p1_name,
                        score_p1=s1,
                        score_p2=s2,
                        session_token=f"bot_{p1_name}"
                    )
                    trm.confirm_match_report(
                        room_code=room_code,
                        round_num=curr_round,
                        table_num=table_idx,
                        confirmer_name=p2_name,
                        session_token=f"bot_{p2_name}",
                        is_admin=True
                    )

                # Reportar en el gestor local
                m.report(score)
                simulated_count += 1

            # Caso 2: Humano vs Bot
            elif (p1_is_bot or p2_is_bot) and not (p1_is_bot and p2_is_bot):
                # Si el usuario ya reportó por la web pero está pendiente de confirmación, el bot auto-confirma
                if room_code and not m.reported:
                    reports = trm.get_room_match_reports(room_code, round_num=curr_round) or []
                    for rep in reports:
                        if rep.get('table_num') == table_idx and rep.get('status') == 'PENDING_CONFIRMATION':
                            bot_name = p1_name if p1_is_bot else p2_name
                            trm.confirm_match_report(
                                room_code=room_code,
                                round_num=curr_round,
                                table_num=table_idx,
                                confirmer_name=bot_name,
                                is_admin=True
                            )
                            # El resultado pasa a confirmado
                            score_str = f"{rep['score_p1']}-{rep['score_p2']}"
                            m.report(score_str)
                            simulated_count += 1
                            break

        if simulated_count > 0:
            ui.manager.recalculate_all_player_stats()
            ui.sync_active_room()
            ui.autosave_tournament()
            if hasattr(ui, 'show_round_view') and ui.manager.status == "running":
                ui.show_round_view()

        return simulated_count

    @staticmethod
    def simulate_bot_drop(ui, notify: bool = True) -> Optional[str]:
        """
        Simula el retiro voluntario (Drop) de uno de los bots que lleve récord perdedor.
        """
        from tournament_room_manager import TournamentRoomManager
        trm = TournamentRoomManager()
        room_code = getattr(ui, 'active_room_code', None)

        # Buscar bot elegible para drop (que esté activo y haya perdido duelos)
        active_bots = [p for p in ui.manager.players if is_bot_player(p.name) and getattr(p, 'active', True)]
        if not active_bots:
            return None

        # Preferir el bot con menor puntaje
        active_bots.sort(key=lambda p: (p.points, getattr(p, '_omw', 0.33)))
        bot_to_drop = active_bots[0]

        bot_name = bot_to_drop.name
        reason = "Retiro voluntario simulado (Drop de prueba)"

        if room_code:
            trm.drop_player(room_code, bot_name, reason=reason)

        ui.manager.drop_player(bot_name, reason=reason)
        ui._dummy_drop_simulated = True

        ui.manager.recalculate_all_player_stats()
        if hasattr(ui, 'sync_active_room'):
            ui.sync_active_room()
        if hasattr(ui, 'autosave_tournament'):
            ui.autosave_tournament()

        if hasattr(ui, 'show_round_view') and ui.manager.status == "running":
            ui.show_round_view()

        if notify:
            try:
                import custom_alerts as messagebox
                messagebox.showinfo(
                    "🚪 Simulación de Drop",
                    f"El duelista virtual '{bot_name}' ha realizado un Drop (retiro voluntario).\n\n"
                    f"• Estado: Retirado de las rondas restantes.\n"
                    f"• Su récord y OMW% se mantendrán para calcular desempates justos de sus rivales anteriores.\n"
                    f"• En las siguientes rondas no será emparejado (generará BYE si el número de duelistas queda impar)."
                )
            except Exception:
                pass
        return bot_name

    @staticmethod
    def finish_dummy_tournament(ui, notify: bool = True) -> str:
        """
        Cierra el torneo de prueba y publica los resultados únicamente en la sala / link de test,
        sin tocar el historial de torneos de la academia ni recalcular el ELO oficial.
        """
        from tournament_room_manager import TournamentRoomManager
        import custom_alerts as messagebox
        trm = TournamentRoomManager()
        room_code = getattr(ui, 'active_room_code', None)

        # 1. Empaquetar standings y rondas
        standings_data = []
        ranked_standings = ui.manager.get_ranked_standings()
        for rank, p in ranked_standings:
            standings_data.append({
                "rank": rank,
                "name": p.name,
                "points": p.points,
                "omw": f"{getattr(p, '_omw', 0.3333) * 100:.2f}%",
                "oomw": f"{getattr(p, '_oomw', 0.3333) * 100:.2f}%",
                "matches_played": p.matches_played,
                "is_bot": is_bot_player(p.name),
                "active": getattr(p, 'active', True),
                "drop_reason": getattr(p, 'drop_reason', '')
            })

        round_history = []
        for r_idx, r_matches in enumerate(ui.manager.rounds, 1):
            m_list = []
            for t_idx, m in enumerate(r_matches, 1):
                m_list.append({
                    "table": t_idx,
                    "p1": m.p1.name if m.p1 else "BYE",
                    "p2": m.p2.name if m.p2 else "BYE",
                    "score": m.result_text,
                    "reported": m.reported
                })
            round_history.append({"round": r_idx, "matches": m_list})

        # 2. Guardar en live_data_json de la sala
        if room_code:
            room = trm.get_room_by_code(room_code)
            if room:
                live = {}
                try:
                    raw_live = room.get('live_data_json')
                    if raw_live:
                        live = json.loads(raw_live) if isinstance(raw_live, str) else raw_live
                except Exception:
                    pass

                live.update({
                    "is_dummy": True,
                    "status": "FINISHED",
                    "standings": standings_data,
                    "round_history": round_history,
                    "total_rounds": ui.manager.total_rounds,
                    "finished_at": datetime.now().strftime("%d-%m-%Y %H:%M:%S")
                })

                trm.update_room_status(
                    room_code=room_code,
                    status="FINISHED",
                    current_round=ui.manager.current_round,
                    live_data_json=live
                )

        # 3. Sincronizar con la nube si está activo
        ui.sync_active_room(status="FINISHED")
        ui._tournament_already_published = True

        # 4. Generar URL dedicada para resultados de prueba
        results_url = DummyTournamentEngine.get_effective_web_url(ui, room_code, is_results=True)

        if notify:
            res = messagebox.askyesno(
                "🧪 Torneo de Prueba Finalizado",
                f"¡El torneo de prueba ha finalizado exitosamente!\n\n"
                f"Los resultados de la simulación han sido publicados en un link dedicado de prueba.\n"
                f"⚠️ El ranking ELO y las estadísticas de la academia NO fueron modificados (Modo Sandbox).\n\n"
                f"¿Deseas abrir la página de resultados en tu navegador?\n\n{results_url}"
            )
            if res:
                webbrowser.open(results_url)

        return results_url
