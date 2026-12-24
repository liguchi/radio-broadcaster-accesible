"""
Gestor de eventos programados para Radio Broadcaster Accesible.
Permite automatizar reproducción de tandas, control de música y transmisión por horario y días.
"""

import os
import threading
import time
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional


ACTION_LABELS = {
    "play_tanda": "Reproducir Tanda / Audio",
    "play_music": "Iniciar / Reanudar Música",
    "pause_music": "Pausar Música",
    "stop_music": "Detener Música",
    "start_broadcast": "Iniciar Transmisión",
    "stop_broadcast": "Detener Transmisión",
}

DAY_NAMES = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


class EventManager:
    """Planificador en segundo plano que ejecuta eventos según hora y día de la semana."""

    def __init__(
        self,
        engine,
        config,
        on_event_triggered: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        self.engine = engine
        self.config = config
        self.on_event_triggered = on_event_triggered
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_triggered: Dict[str, str] = {}

    def start(self) -> None:
        """Inicia el hilo verificador de eventos."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Detiene el hilo verificador de eventos."""
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def get_events(self) -> List[Dict[str, Any]]:
        """Devuelve la lista de eventos guardados."""
        with self._lock:
            return list(self.config.get("scheduled_events", []))

    def save_events(self, events: List[Dict[str, Any]]) -> None:
        """Guarda la lista de eventos en la configuración."""
        with self._lock:
            self.config.set("scheduled_events", list(events))

    def add_event(
        self,
        name: str,
        time_str: str,
        days: List[int],
        action: str,
        target: str = "",
        enabled: bool = True,
    ) -> Dict[str, Any]:
        """Crea y guarda un nuevo evento programado."""
        ev = {
            "id": uuid.uuid4().hex[:8],
            "name": name.strip() or ACTION_LABELS.get(action, "Evento"),
            "time": time_str,
            "days": sorted(set(int(d) for d in days if 0 <= int(d) <= 6)),
            "action": action,
            "target": target,
            "enabled": bool(enabled),
        }
        events = self.get_events()
        events.append(ev)
        self.save_events(events)
        return ev

    def update_event(self, index: int, updated: Dict[str, Any]) -> bool:
        """Actualiza un evento existente por índice."""
        events = self.get_events()
        if not (0 <= index < len(events)):
            return False
        ev_id = events[index].get("id") or uuid.uuid4().hex[:8]
        updated["id"] = ev_id
        events[index] = updated
        self.save_events(events)
        return True

    def remove_event(self, index: int) -> bool:
        """Elimina un evento por índice."""
        events = self.get_events()
        if not (0 <= index < len(events)):
            return False
        del events[index]
        self.save_events(events)
        return True

    def toggle_event(self, index: int) -> Optional[bool]:
        """Alterna el estado habilitado/deshabilitado de un evento."""
        events = self.get_events()
        if not (0 <= index < len(events)):
            return None
        new_state = not bool(events[index].get("enabled", True))
        events[index]["enabled"] = new_state
        self.save_events(events)
        return new_state

    def _loop(self) -> None:
        while self._running:
            try:
                self.check_and_run(datetime.now())
            except Exception as e:
                print(f"Error en EventManager: {e}")
            time.sleep(1.0)

    def check_and_run(self, now: datetime) -> List[Dict[str, Any]]:
        """Verifica si algún evento coincide con la fecha/hora actual y lo ejecuta."""
        hhmm = now.strftime("%H:%M")
        minute_key = now.strftime("%Y-%m-%d %H:%M")
        weekday = now.weekday()  # 0=Lun .. 6=Dom

        triggered: List[Dict[str, Any]] = []
        for ev in self.get_events():
            if not ev.get("enabled", True):
                continue
            if ev.get("time") != hhmm:
                continue
            days = ev.get("days", [])
            if days and weekday not in days:
                continue
            ev_id = ev.get("id", f"{hhmm}_{ev.get('name', '')}")
            if self._last_triggered.get(ev_id) == minute_key:
                continue

            self._last_triggered[ev_id] = minute_key
            self._execute_action(ev)
            triggered.append(ev)
            if self.on_event_triggered:
                try:
                    self.on_event_triggered(ev)
                except Exception:
                    pass
        return triggered

    def _execute_action(self, ev: Dict[str, Any]) -> None:
        """Ejecuta la acción configurada en el motor de audio."""
        action = ev.get("action", "")
        target = ev.get("target", "")

        if action == "play_tanda":
            if target and os.path.isfile(target):
                self.engine.tandas_player.set_playlist([target], 0)
                self.engine.tandas_player.play(0)
        elif action == "play_music":
            self.engine.player.play()
        elif action == "pause_music":
            if self.engine.player.is_playing and not self.engine.player.is_paused:
                self.engine.player.pause()
        elif action == "stop_music":
            self.engine.player.stop()
        elif action == "start_broadcast":
            if not self.engine.is_broadcasting:
                self.engine.toggle_broadcast()
        elif action == "stop_broadcast":
            if self.engine.is_broadcasting:
                self.engine.toggle_broadcast()
