"""
Gestor de configuración para Radio Broadcaster Accesible.
Guarda y carga las preferencias del usuario en formato JSON con escritura atómica.
"""

import os
import json
from typing import Any, Dict, List


class AppConfig:
    """Gestiona la persistencia de configuraciones de audio, servidor y accesibilidad."""

    DEFAULT_CONFIG: Dict[str, Any] = {
        # Volúmenes (0-100 para música/tandas/monitoreo, 0-150 para micrófono)
        "music_volume": 80,
        "tandas_volume": 80,
        "mic_volume": 100,
        "monitor_volume": 80,
        "monitor_mic": False,  # Evita acople de micrófono en auriculares por defecto
        # Atenuación automática (Auto-Ducking) y Modo Karaoke
        "ducking_enabled": True,
        "ducking_level": 25,  # La música baja al 25% al hablar
        "ducking_speed_ms": 150,
        "karaoke_enabled": False,
        "karaoke_level": 15,  # La música baja al 15% para cantar encima
        # Dispositivos de audio
        "input_device": None,   # Nombre o ID del dispositivo de micrófono
        "output_device": None,  # Nombre o ID del dispositivo de salida/monitoreo
        # Modo de transmisión ("local" o "icecast")
        "server_mode": "local",
        # Configuración Icecast 2 / Shoutcast
        "icecast_host": "localhost",
        "icecast_port": 8000,
        "icecast_mount": "/en_vivo.mp3",
        "icecast_password": "hackme",
        "icecast_bitrate": 128,
        "icecast_name": "Radio Accesible Online",
        "icecast_description": "Emisión de radio accesible con wxPython",
        "icecast_genre": "Variado",
        "icecast_url": "http://localhost:8000",
        # Servidor local integrado
        "local_server_port": 8000,
        "local_server_mount": "/en_vivo.mp3",
        # Modo de reproducción de música ("loop_all", "repeat_one", "shuffle", "stop_after")
        "playback_mode": "loop_all",
        "tandas_playback_mode": "stop_after",
        "crossfade_enabled": False,
        "crossfade_seconds": 3,
        "auto_tanda_enabled": False,
        "auto_tanda_every_n_tracks": 3,
        "recordings_dir": "",
        # Fade In / Fade Out del reproductor de música
        "fade_enabled": True,
        "fade_in_ms": 1500,
        "fade_out_ms": 2000,
        # Preferencias de accesibilidad
        "sound_cues": True,
        "speech_enabled": True,
        # Listas de reproducción guardadas (rutas de archivos)
        "playlist": [],
        "tandas_playlist": [],
        "last_folder": "",
        "last_playlist_folder": "",
        # Efectos de micrófono
        "mic_effects": {
            "gain_enabled": False,
            "gain_db": 0.0,
            "gate_enabled": False,
            "gate_threshold_db": -45.0,
            "gate_release_ms": 150.0,
            "eq_enabled": False,
            "eq_low_db": 0.0,
            "eq_mid_db": 0.0,
            "eq_high_db": 0.0,
            "comp_enabled": False,
            "comp_threshold_db": -18.0,
            "comp_ratio": 4.0,
            "comp_makeup_db": 4.0,
            "delay_enabled": False,
            "delay_time_ms": 250.0,
            "delay_feedback": 0.35,
            "delay_mix": 0.25,
            "reverb_enabled": False,
            "reverb_mix": 0.25,
            "reverb_decay": 0.45,
            "limiter_enabled": False,
            "limiter_ceiling_db": -1.0,
        },
        # Botonera de efectos / samples
        "soundboard_volume": 90,
        "soundboard_samples": [],  # Lista de dicts: {"name": str, "path": str, "shortcut": str}
        # Gestor de pisadores (con ducking automático)
        "pisadores_samples": [],   # Lista de dicts: {"name": str, "path": str, "shortcut": str}
        # Normalización, Grabación y Auto-DJ
        "auto_normalize": True,
        "record_folder": "",
        "autodj_enabled": False,
        "autodj_every_n": 3,
        # Detector de silencios, EQ Master y Control Remoto Web
        "silence_detector_enabled": False,
        "silence_threshold_sec": 5,
        "master_eq_enabled": False,
        "web_remote_enabled": False,
        "web_remote_port": 8085,
        # Gestor de eventos programados
        "scheduled_events": [],
    }

    def __init__(self, filename: str = "radio_config.json"):
        appdata = os.getenv("APPDATA")
        if appdata:
            self.config_dir = os.path.join(appdata, "RadioBroadcasterAccesible")
        else:
            self.config_dir = os.path.dirname(os.path.abspath(__file__))

        try:
            os.makedirs(self.config_dir, exist_ok=True)
        except Exception:
            self.config_dir = os.path.dirname(os.path.abspath(__file__))

        self.config_path = os.path.join(self.config_dir, filename)
        self.data: Dict[str, Any] = dict(self.DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        """Carga las preferencias desde el archivo JSON si existe."""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        self.data.update(loaded)
            except Exception as e:
                print(f"Aviso al cargar configuración: {e}. Se usarán valores predeterminados.")

    def save(self) -> None:
        """Guarda las preferencias actuales mediante escritura atómica para evitar corrupción."""
        temp_path = self.config_path + ".tmp"
        try:
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=4, ensure_ascii=False)
            os.replace(temp_path, self.config_path)
        except Exception as e:
            print(f"Error al guardar configuración: {e}")
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except Exception:
                    pass

    def get(self, key: str, default: Any = None) -> Any:
        """Obtiene un valor de configuración."""
        return self.data.get(key, default if default is not None else self.DEFAULT_CONFIG.get(key))

    def set(self, key: str, value: Any, auto_save: bool = True) -> None:
        """Establece un valor de configuración y lo guarda opcionalmente."""
        self.data[key] = value
        if auto_save:
            self.save()

    def export_profile(self, filepath: str) -> None:
        """Exporta toda la configuración actual a un archivo JSON de perfil."""
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=4, ensure_ascii=False)

    def import_profile(self, filepath: str) -> None:
        """Importa un perfil de configuración desde un archivo JSON y lo guarda."""
        with open(filepath, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if not isinstance(loaded, dict):
            raise ValueError("El archivo de perfil no tiene un formato JSON válido.")
        merged = self.DEFAULT_CONFIG.copy()
        for k, v in loaded.items():
            merged[k] = v
        self.data = merged
        self.save()


_CONFIG_INSTANCE = None

def get_config() -> AppConfig:
    """Retorna la instancia global única de la configuración."""
    global _CONFIG_INSTANCE
    if _CONFIG_INSTANCE is None:
        _CONFIG_INSTANCE = AppConfig()
    return _CONFIG_INSTANCE
