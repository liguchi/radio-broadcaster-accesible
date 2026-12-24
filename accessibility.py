"""
Módulo de accesibilidad integral para lectores de pantalla (NVDA, JAWS, Narrador de Windows).
Proporciona avisos verbales instantáneos mediante NVDA Controller Client,
señales sonoras táctiles (earcons) y soporte nativo accesible para controles wxPython.
"""

import os
import sys
import ctypes
import threading
import winsound
from typing import Optional, Callable


class AccessibleSpeaker:
    """Emite anuncios hablados y señales sonoras para usuarios de lectores de pantalla."""

    def __init__(self, main_frame=None):
        self.main_frame = main_frame
        self._nvda_client = None
        self._sound_cues_enabled = True
        self._speech_enabled = True
        self._init_nvda()

    def _init_nvda(self) -> None:
        """Intenta cargar nvdaControllerClient64.dll desde varias rutas posibles."""
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        base_dir = os.path.dirname(os.path.abspath(__file__))
        parent_dir = os.path.dirname(base_dir)
        meipass = getattr(sys, "_MEIPASS", "")

        possible_paths = [
            os.path.join(meipass, "nvdaControllerClient64.dll") if meipass else "",
            os.path.join(base_dir, "nvdaControllerClient64.dll"),
            os.path.join(parent_dir, "nvdaControllerClient64.dll"),
            os.path.join(exe_dir, "nvdaControllerClient64.dll"),
            os.path.join(os.getcwd(), "nvdaControllerClient64.dll"),
            r"C:\Program Files\NVDA\nvdaControllerClient64.dll",
        ]

        for p in possible_paths:
            if p and os.path.exists(p):
                try:
                    client = ctypes.cdll.LoadLibrary(os.path.abspath(p))
                    client.nvdaController_testIfRunning.restype = ctypes.c_long
                    client.nvdaController_speakText.argtypes = [ctypes.c_wchar_p]
                    client.nvdaController_speakText.restype = ctypes.c_long
                    client.nvdaController_cancelSpeech.restype = ctypes.c_long

                    if client.nvdaController_testIfRunning() == 0:
                        self._nvda_client = client
                        break
                except Exception:
                    pass

    def is_nvda_active(self) -> bool:
        """Verifica si NVDA está ejecutándose activamente."""
        if self._nvda_client:
            try:
                return self._nvda_client.nvdaController_testIfRunning() == 0
            except Exception:
                return False
        return False

    def speak(self, text: str, interrupt: bool = False) -> bool:
        """Envía el texto al sintetizador de NVDA si está activo."""
        if not self._speech_enabled or not text:
            return False

        if self._nvda_client and self.is_nvda_active():
            try:
                if interrupt:
                    self._nvda_client.nvdaController_cancelSpeech()
                res = self._nvda_client.nvdaController_speakText(text)
                return res == 0
            except Exception:
                pass
        return False

    def play_sound_cue(self, cue_name: str) -> None:
        """Reproduce una señal sonora accesible en segundo plano para no bloquear la interfaz."""
        if not self._sound_cues_enabled or not cue_name:
            return

        def _play():
            try:
                if cue_name == "mic_on":
                    # Tono ascendente nítido (micrófono abierto / al aire)
                    winsound.Beep(587, 50)
                    winsound.Beep(880, 70)
                elif cue_name == "mic_off":
                    # Tono descendente (micrófono silenciado)
                    winsound.Beep(880, 50)
                    winsound.Beep(587, 70)
                elif cue_name == "stream_start":
                    # Acorde ascendente C-E-G (emisión iniciada)
                    winsound.Beep(523, 60)
                    winsound.Beep(659, 60)
                    winsound.Beep(784, 100)
                elif cue_name == "stream_stop":
                    # Acorde descendente G-C (emisión detenida)
                    winsound.Beep(784, 70)
                    winsound.Beep(523, 120)
                elif cue_name == "ducking_on":
                    # Señal de atenuación activada
                    winsound.Beep(700, 50)
                elif cue_name == "ducking_off":
                    # Señal de atenuación desactivada
                    winsound.Beep(450, 50)
                elif cue_name == "track_next":
                    # Señal de avance de pista
                    winsound.Beep(1046, 35)
                elif cue_name == "track_prev":
                    # Señal de pista anterior
                    winsound.Beep(784, 35)
                elif cue_name == "volume_change":
                    # Clic suave de volumen
                    winsound.Beep(1200, 15)
                elif cue_name == "error":
                    # Aviso sonoro de alerta o desconexión
                    winsound.Beep(280, 150)
                elif cue_name == "success":
                    winsound.MessageBeep(winsound.MB_OK)
            except Exception:
                pass

        threading.Thread(target=_play, daemon=True).start()

    def announce(self, message: str, sound_cue: Optional[str] = None, interrupt: bool = False) -> None:
        """
        Emite un anuncio textual completo y seguro entre hilos:
        1. Reproduce la señal sonora si se especifica.
        2. Notifica por voz mediante NVDA.
        3. Actualiza el mensaje en la barra de estado de forma thread-safe con wx.CallAfter.
        """
        if not message:
            return

        # 1. Reproducir señal sonora
        if sound_cue:
            self.play_sound_cue(sound_cue)

        # 2. Voz con NVDA
        self.speak(message, interrupt=interrupt)

        # 3. Barra de estado accesible con seguridad entre hilos
        if self.main_frame and hasattr(self.main_frame, "set_status"):
            try:
                import wx
                if wx.IsMainThread():
                    self.main_frame.set_status(message)
                else:
                    wx.CallAfter(self.main_frame.set_status, message)
            except Exception:
                try:
                    self.main_frame.set_status(message)
                except Exception:
                    pass

    def set_sound_cues_enabled(self, enabled: bool) -> None:
        self._sound_cues_enabled = enabled

    def set_speech_enabled(self, enabled: bool) -> None:
        self._speech_enabled = enabled


_SPEAKER_INSTANCE = None

def get_speaker(main_frame=None) -> AccessibleSpeaker:
    """Obtiene la instancia singleton del locutor de accesibilidad."""
    global _SPEAKER_INSTANCE
    if _SPEAKER_INSTANCE is None:
        _SPEAKER_INSTANCE = AccessibleSpeaker(main_frame)
    elif main_frame and _SPEAKER_INSTANCE.main_frame is None:
        _SPEAKER_INSTANCE.main_frame = main_frame
    return _SPEAKER_INSTANCE


def setup_accessible_control(control, name: str, help_text: Optional[str] = None) -> None:
    """Configura el nombre accesible y texto de ayuda para lectores de pantalla en un control wx."""
    try:
        control.SetName(name)
        if help_text:
            control.SetHelpText(help_text)
            control.SetToolTip(help_text)
    except Exception:
        pass


def announce_speech(text: str, enabled: bool = True, interrupt: bool = True) -> None:
    """Anuncia un texto por voz usando el locutor singleton."""
    if enabled:
        get_speaker().speak(text, interrupt=interrupt)


def play_cue(cue_type: str) -> None:
    """Reproduce una señal sonora corta usando el locutor singleton."""
    get_speaker().play_sound_cue(cue_type)
