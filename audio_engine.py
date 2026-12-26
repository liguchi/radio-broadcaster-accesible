"""
Motor de audio y mezcla en tiempo real (Audio Engine).
Gestiona:
1. Reproducción de música local con streaming eficiente de archivos (WAV, MP3, FLAC, OGG, etc.).
2. Captura y activación de micrófono con SoundDevice con fallback inteligente.
3. Mezcla en tiempo real con volúmenes independientes y atenuación automática (Auto-Ducking).
4. Monitoreo local en auriculares/altavoces sin retroalimentación de micrófono.
5. Desacoplamiento de codificación MP3 en hilo independiente para garantizar cero cortes de audio.
"""

import os
import time
import threading
import queue
import random
from typing import List, Optional, Callable, Dict, Any, Tuple

import numpy as np
import sounddevice as sd
import soundfile as sf

from .encoder import Mp3Encoder
from .broadcaster import BroadcastManager
from .mic_effects import MicEffectsProcessor


SAMPLE_RATE = 44100
BLOCK_SIZE = 2048  # ~46ms por bloque: balance ideal de latencia y estabilidad sin cortes


class TrackPlayer:
    """Reproductor de música local basado en streaming por bloques con SoundFile."""

    def __init__(self, on_track_end: Optional[Callable[[], None]] = None, on_error: Optional[Callable[[str], None]] = None):
        self.playlist: List[str] = []
        self.current_index: int = -1
        self.is_playing: bool = False
        self.is_paused: bool = False
        self.playback_mode: str = "loop_all"  # loop_all, repeat_one, shuffle, stop_after

        self._current_file: Optional[sf.SoundFile] = None
        self._current_frames_read: int = 0
        self._total_frames: int = 0
        self._orig_sr: int = 44100
        self._is_advancing: bool = False  # Bandera de protección anti-carreras en EOF
        self._lock = threading.Lock()
        self.on_track_end = on_track_end
        self.on_error = on_error

        # Configuración de Fade In / Fade Out
        self.fade_enabled: bool = False
        self.fade_in_ms: int = 1500
        self.fade_out_ms: int = 2000
        self._fade_gain: float = 1.0
        self._fade_state: str = "none"  # "none", "in", "out_stop", "out_pause", "out_eof"
        self._fade_step_per_frame: float = 0.0
        self.auto_normalize: bool = False
        self._agc_gain: float = 1.0
        self.queued_index: Optional[int] = None

    def queue_track(self, index: int) -> bool:
        """Marca una pista para reproducirse a continuación."""
        with self._lock:
            if 0 <= index < len(self.playlist):
                self.queued_index = index
                return True
            return False

    def set_fade(self, enabled: bool, fade_in_ms: Optional[int] = None, fade_out_ms: Optional[int] = None) -> None:
        """Configura el fade in y fade out del reproductor."""
        with self._lock:
            self.fade_enabled = bool(enabled)
            if fade_in_ms is not None:
                self.fade_in_ms = max(0, int(fade_in_ms))
            if fade_out_ms is not None:
                self.fade_out_ms = max(0, int(fade_out_ms))
            if not self.fade_enabled:
                self._fade_state = "none"
                self._fade_gain = 1.0
                self._fade_step_per_frame = 0.0

    def _start_fade_in_unlocked(self) -> None:
        """Inicia un fade in si está habilitado."""
        if self.fade_enabled and self.fade_in_ms > 0:
            self._fade_gain = 0.0
            self._fade_state = "in"
            fade_frames = max(1, int(SAMPLE_RATE * self.fade_in_ms / 1000.0))
            self._fade_step_per_frame = 1.0 / fade_frames
        else:
            self._fade_gain = 1.0
            self._fade_state = "none"
            self._fade_step_per_frame = 0.0

    def _start_fade_out_unlocked(self, target_state: str, duration_ms: Optional[int] = None) -> None:
        """Inicia un fade out hacia el estado objetivo ('out_stop', 'out_pause', 'out_eof')."""
        ms = self.fade_out_ms if duration_ms is None else duration_ms
        if self.fade_enabled and ms > 0 and self._fade_gain > 0.0:
            self._fade_state = target_state
            fade_frames = max(1, int(SAMPLE_RATE * ms / 1000.0))
            self._fade_step_per_frame = self._fade_gain / fade_frames
        else:
            self._fade_state = "none"
            self._fade_gain = 1.0
            self._fade_step_per_frame = 0.0

    def set_playlist(self, tracks: List[str], start_index: int = 0) -> None:
        """Establece la lista de reproducción."""
        with self._lock:
            self.playlist = list(tracks)
            if 0 <= start_index < len(self.playlist):
                self.current_index = start_index
            else:
                self.current_index = 0 if self.playlist else -1

    def remove_track(self, index: int) -> bool:
        """Elimina una pista de la lista manteniendo la sincronía del índice actual."""
        with self._lock:
            if not (0 <= index < len(self.playlist)):
                return False

            del self.playlist[index]

            if not self.playlist:
                self.current_index = -1
                self.is_playing = False
                self.is_paused = False
                self._close_file_unlocked()
                return True

            if index < self.current_index:
                self.current_index -= 1
            elif index == self.current_index:
                # Si se eliminó la que estaba reproduciéndose, pasar a la siguiente
                if self.current_index >= len(self.playlist):
                    self.current_index = 0
                if self.is_playing:
                    self._open_current_file_unlocked()
            return True

    def play(self, index: Optional[int] = None) -> bool:
        """Inicia la reproducción de una pista o reanuda si estaba en pausa."""
        with self._lock:
            if not self.playlist:
                return False

            if index is not None and 0 <= index < len(self.playlist):
                if index != self.current_index or self._current_file is None:
                    self.current_index = index
                    if not self._open_current_file_unlocked():
                        return False
                self.is_playing = True
                self.is_paused = False
                self._is_advancing = False
                self._start_fade_in_unlocked()
                return True

            if self.is_paused and self._current_file is not None:
                self.is_playing = True
                self.is_paused = False
                self._start_fade_in_unlocked()
                return True

            if self.current_index < 0 or self.current_index >= len(self.playlist):
                self.current_index = 0

            if not self._open_current_file_unlocked():
                return False

            self.is_playing = True
            self.is_paused = False
            self._is_advancing = False
            self._start_fade_in_unlocked()
            return True

    def pause(self) -> None:
        """Pone en pausa o reanuda la reproducción."""
        with self._lock:
            if not self.is_playing:
                return
            if self.is_paused:
                self.is_paused = False
                self._start_fade_in_unlocked()
            else:
                if self.fade_enabled and self.fade_out_ms > 0 and self._fade_state != "out_pause":
                    self._start_fade_out_unlocked("out_pause")
                else:
                    self.is_paused = True
                    self._fade_state = "none"
                    self._fade_gain = 1.0

    def stop(self) -> None:
        """Detiene la reproducción y cierra el archivo para liberar recursos."""
        with self._lock:
            if self.is_playing and not self.is_paused and self.fade_enabled and self.fade_out_ms > 0 and self._fade_state != "out_stop":
                self._start_fade_out_unlocked("out_stop")
                return
            self.is_playing = False
            self.is_paused = False
            self._is_advancing = False
            self._fade_state = "none"
            self._fade_gain = 1.0
            self._close_file_unlocked()

    def next_track(self) -> bool:
        """Avanza a la siguiente canción según el modo de reproducción."""
        with self._lock:
            if not self.playlist:
                return False

            if self.queued_index is not None and 0 <= self.queued_index < len(self.playlist):
                self.current_index = self.queued_index
                self.queued_index = None
            elif self.playback_mode == "shuffle":
                if len(self.playlist) > 1:
                    new_idx = self.current_index
                    while new_idx == self.current_index:
                        new_idx = random.randint(0, len(self.playlist) - 1)
                    self.current_index = new_idx
                else:
                    self.current_index = 0
            elif self.playback_mode == "repeat_one":
                # Se mantiene en la misma pista
                pass
            else:
                self.current_index += 1
                if self.current_index >= len(self.playlist):
                    if self.playback_mode == "stop_after":
                        self.is_playing = False
                        self.is_paused = False
                        self._is_advancing = False
                        self._close_file_unlocked()
                        return False
                    self.current_index = 0

            success = self._open_current_file_unlocked()
            self.is_playing = success
            self.is_paused = False
            self._is_advancing = False
            if success:
                self._start_fade_in_unlocked()
            return success

    def prev_track(self) -> bool:
        """Retrocede a la pista anterior."""
        with self._lock:
            if not self.playlist:
                return False

            # Si ya avanzó más de 3 segundos, reiniciar la pista actual
            current_sec = self._get_current_seconds_unlocked()
            if current_sec > 3.0:
                if self._current_file:
                    try:
                        self._current_file.seek(0)
                        self._current_frames_read = 0
                    except Exception:
                        pass
                return True

            self.current_index -= 1
            if self.current_index < 0:
                self.current_index = len(self.playlist) - 1

            success = self._open_current_file_unlocked()
            self.is_playing = success
            self.is_paused = False
            self._is_advancing = False
            if success:
                self._start_fade_in_unlocked()
            return success

    def seek(self, seconds: float) -> None:
        """Salta a una posición específica en segundos."""
        with self._lock:
            if self._current_file and self._orig_sr > 0:
                target_frame = int(seconds * self._orig_sr)
                target_frame = max(0, min(target_frame, self._total_frames))
                try:
                    self._current_file.seek(target_frame)
                    self._current_frames_read = target_frame
                except Exception:
                    pass

    def _open_current_file_unlocked(self) -> bool:
        """Abre el archivo actual de la lista de reproducción con manejo de errores."""
        self._close_file_unlocked()
        if 0 <= self.current_index < len(self.playlist):
            path = self.playlist[self.current_index]
            if os.path.exists(path):
                try:
                    f = sf.SoundFile(path, mode="r")
                    self._current_file = f
                    self._total_frames = len(f)
                    self._orig_sr = max(1, f.samplerate)
                    self._current_frames_read = 0
                    return True
                except Exception as e:
                    print(f"Error al abrir archivo de audio {path}: {e}")
                    self._current_file = None
                    if self.on_error:
                        try:
                            self.on_error(f"No se pudo reproducir {os.path.basename(path)}")
                        except Exception:
                            pass
                    return False
        return False

    def _close_file_unlocked(self) -> None:
        """Cierra el archivo actual."""
        if self._current_file:
            try:
                self._current_file.close()
            except Exception:
                pass
            self._current_file = None
            self._current_frames_read = 0
            self._total_frames = 0

    def _get_current_seconds_unlocked(self) -> float:
        """Retorna el tiempo transcurrido en segundos."""
        if self._orig_sr > 0:
            return self._current_frames_read / float(self._orig_sr)
        return 0.0

    def get_progress(self) -> Tuple[float, float, str]:
        """Retorna (segundos_actuales, segundos_totales, nombre_pista)."""
        with self._lock:
            if not self.playlist or self.current_index < 0 or self.current_index >= len(self.playlist):
                return 0.0, 0.0, ""
            track_name = os.path.basename(self.playlist[self.current_index])
            cur_sec = self._get_current_seconds_unlocked()
            tot_sec = self._total_frames / float(self._orig_sr) if self._orig_sr > 0 else 0.0
            return cur_sec, tot_sec, track_name

    def read_chunk(self, num_frames: int) -> np.ndarray:
        """Lee un bloque de muestras estéreo remuestreado a SAMPLE_RATE (44100 Hz)."""
        with self._lock:
            silence = np.zeros((num_frames, 2), dtype=np.float32)
            if not self.is_playing or self.is_paused or self._current_file is None:
                return silence

            try:
                orig_sr = self._orig_sr
                if orig_sr == SAMPLE_RATE:
                    data = self._current_file.read(num_frames, dtype="float32")
                    is_eof = (len(data) < num_frames)
                else:
                    req_frames = max(1, int(round(num_frames * orig_sr / SAMPLE_RATE)))
                    raw = self._current_file.read(req_frames, dtype="float32")
                    orig_len = len(raw)
                    is_eof = (orig_len < req_frames)

                    if orig_len == 0:
                        data = np.zeros((0, 2), dtype=np.float32)
                    else:
                        if raw.ndim == 1:
                            raw = np.column_stack((raw, raw))
                        elif raw.shape[1] == 1:
                            raw = np.column_stack((raw[:, 0], raw[:, 0]))

                        if not is_eof:
                            # Producción exacta de num_frames
                            orig_x = np.linspace(0, 1, orig_len)
                            target_x = np.linspace(0, 1, num_frames)
                            resampled = np.zeros((num_frames, raw.shape[1]), dtype=np.float32)
                            for ch in range(raw.shape[1]):
                                resampled[:, ch] = np.interp(target_x, orig_x, raw[:, ch])
                            data = resampled
                        else:
                            # Fragmento final antes de EOF
                            target_len = max(1, int(round(orig_len * SAMPLE_RATE / orig_sr)))
                            orig_x = np.linspace(0, 1, orig_len)
                            target_x = np.linspace(0, 1, target_len)
                            resampled = np.zeros((target_len, raw.shape[1]), dtype=np.float32)
                            for ch in range(raw.shape[1]):
                                resampled[:, ch] = np.interp(target_x, orig_x, raw[:, ch])
                            data = resampled

                try:
                    self._current_frames_read = self._current_file.tell()
                except Exception:
                    pass

                # Normalización estéreo
                if data.ndim == 1:
                    data = np.column_stack((data, data))
                elif data.shape[1] == 1:
                    data = np.column_stack((data[:, 0], data[:, 0]))

                # Normalización automática suave (AGC)
                if self.auto_normalize and len(data) > 0:
                    rms = float(np.sqrt(np.mean(data * data) + 1e-12))
                    if rms > 0.005:
                        target_gain = min(2.5, max(0.3, 0.22 / rms))
                        self._agc_gain += (target_gain - self._agc_gain) * 0.05
                    data = np.clip(data * self._agc_gain, -1.0, 1.0)

                # Rellenar con ceros si es el último fragmento
                if len(data) < num_frames:
                    pad = np.zeros((num_frames - len(data), 2), dtype=np.float32)
                    data = np.vstack((data, pad)) if len(data) > 0 else pad
                    is_eof = True

                # Iniciar fade out automático antes del final de la pista
                if (
                    self.fade_enabled
                    and self.fade_out_ms > 0
                    and self._fade_state == "none"
                    and self._total_frames > 0
                ):
                    remaining_orig = max(0, self._total_frames - self._current_frames_read)
                    remaining_out_frames = int(round(remaining_orig * SAMPLE_RATE / max(1, self._orig_sr)))
                    fade_out_frames = max(1, int(SAMPLE_RATE * self.fade_out_ms / 1000.0))
                    if remaining_out_frames <= fade_out_frames:
                        self._fade_state = "out_eof"
                        self._fade_step_per_frame = self._fade_gain / max(1, remaining_out_frames)

                # Aplicar envolvente de fade in / fade out
                if self._fade_state == "in":
                    gains = self._fade_gain + np.arange(1, num_frames + 1, dtype=np.float32) * self._fade_step_per_frame
                    gains = np.clip(gains, 0.0, 1.0)
                    self._fade_gain = float(gains[-1])
                    data = data * gains[:, np.newaxis]
                    if self._fade_gain >= 1.0:
                        self._fade_state = "none"
                elif self._fade_state in ("out_stop", "out_pause", "out_eof"):
                    gains = self._fade_gain - np.arange(1, num_frames + 1, dtype=np.float32) * self._fade_step_per_frame
                    gains = np.clip(gains, 0.0, 1.0)
                    self._fade_gain = float(gains[-1])
                    data = data * gains[:, np.newaxis]
                    if self._fade_gain <= 0.0:
                        if self._fade_state == "out_stop":
                            self.is_playing = False
                            self.is_paused = False
                            self._is_advancing = False
                            self._fade_state = "none"
                            self._fade_gain = 1.0
                            self._close_file_unlocked()
                        elif self._fade_state == "out_pause":
                            self.is_paused = True
                            self._fade_state = "none"
                            self._fade_gain = 1.0
                        elif self._fade_state == "out_eof":
                            self._fade_state = "none"

                # Disparo único y seguro de avance de pista
                if is_eof and not self._is_advancing and self.is_playing:
                    self._is_advancing = True
                    threading.Thread(target=self._advance_on_eof, daemon=True).start()

                return data.astype(np.float32)

            except Exception as e:
                print(f"Error al leer bloque de música: {e}")
                return silence

    def _advance_on_eof(self) -> None:
        """Avanza de pista al llegar al final del archivo."""
        if self.next_track():
            if self.on_track_end:
                try:
                    self.on_track_end()
                except Exception:
                    pass
        else:
            self._is_advancing = False


class MicCapture:
    """Captura de audio de micrófono en vivo mediante SoundDevice InputStream con fallback."""

    def __init__(self, device: Optional[Any] = None):
        self.device = device
        self.is_mic_open: bool = False
        self._stream: Optional[sd.InputStream] = None
        self._queue = queue.Queue(maxsize=30)
        self._lock = threading.Lock()
        self._in_channels = 1

    def start(self, device: Optional[Any] = None) -> bool:
        """Inicia el stream de captura de micrófono con fallback al dispositivo predeterminado."""
        self.stop()
        with self._lock:
            if device is not None:
                self.device = device

            def _try_open(dev_target):
                try:
                    dev_info = sd.query_devices(dev_target, "input")
                    max_ch = dev_info.get("max_input_channels", 1)
                    in_ch = 2 if max_ch >= 2 else 1
                except Exception:
                    in_ch = 1

                def _callback(indata, frames, time_info, status):
                    if not self.is_mic_open:
                        return

                    if in_ch == 1:
                        chunk = np.column_stack((indata[:, 0], indata[:, 0]))
                    else:
                        chunk = indata[:, :2].copy()

                    if self._queue.full():
                        try:
                            self._queue.get_nowait()
                        except queue.Empty:
                            pass
                    try:
                        self._queue.put_nowait(chunk.astype(np.float32))
                    except Exception:
                        pass

                stream = sd.InputStream(
                    samplerate=SAMPLE_RATE,
                    device=dev_target,
                    channels=in_ch,
                    blocksize=BLOCK_SIZE,
                    dtype="float32",
                    callback=_callback,
                )
                stream.start()
                return stream, in_ch

            # 1. Intentar abrir el dispositivo solicitado
            try:
                self._stream, self._in_channels = _try_open(self.device)
                return True
            except Exception as e:
                print(f"Aviso: No se pudo abrir micrófono en dispositivo {self.device}: {e}. Intentando predeterminado.")

            # 2. Si falló y no era el predeterminado, intentar con el predeterminado del sistema
            if self.device is not None:
                try:
                    self._stream, self._in_channels = _try_open(None)
                    self.device = None
                    return True
                except Exception as e2:
                    print(f"Error crítico al abrir micrófono predeterminado: {e2}")

            self._stream = None
            return False

    def toggle_mic(self) -> bool:
        """Alterna el micrófono entre abierto y silenciado."""
        self.is_mic_open = not self.is_mic_open
        if not self.is_mic_open:
            self._flush_queue()
        return self.is_mic_open

    def set_mic_open(self, state: bool) -> None:
        """Abre o silencia el micrófono explícitamente."""
        self.is_mic_open = state
        if not self.is_mic_open:
            self._flush_queue()

    def _flush_queue(self) -> None:
        """Vacía cualquier muestra acumulada al silenciar para evitar eco tardío."""
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def read_chunk(self, num_frames: int) -> np.ndarray:
        """Lee el bloque actual de micrófono o silencio si está cerrado."""
        if not self.is_mic_open:
            return np.zeros((num_frames, 2), dtype=np.float32)

        try:
            chunk = self._queue.get_nowait()
            if len(chunk) < num_frames:
                pad = np.zeros((num_frames - len(chunk), 2), dtype=np.float32)
                return np.vstack((chunk, pad))
            return chunk[:num_frames]
        except queue.Empty:
            return np.zeros((num_frames, 2), dtype=np.float32)

    def stop(self) -> None:
        """Detiene y cierra el stream del micrófono."""
        with self._lock:
            if self._stream:
                try:
                    self._stream.stop()
                    self._stream.close()
                except Exception:
                    pass
                self._stream = None
            self._flush_queue()


class SoundboardEngine:
    """Motor de botonera de efectos/samples para disparo instantáneo en tiempo real."""

    def __init__(self, config, config_key: str = "soundboard_samples"):
        self.config = config
        self.config_key = config_key
        self._lock = threading.Lock()
        self.samples: List[Dict[str, Any]] = []
        self._cache: Dict[str, np.ndarray] = {}
        self._active_voices: List[List[Any]] = []  # [[audio_array, pos], ...]
        self.load_from_config()

    def load_from_config(self) -> None:
        raw = self.config.get(self.config_key, [])
        with self._lock:
            self.samples = [dict(item) for item in raw if isinstance(item, dict) and item.get("path")]

    def _save_to_config(self) -> None:
        self.config.set(self.config_key, [dict(s) for s in self.samples])

    def _decode_file(self, path: str) -> Optional[np.ndarray]:
        if path in self._cache:
            return self._cache[path]
        if not os.path.exists(path):
            return None
        try:
            data, sr = sf.read(path, dtype="float32", always_2d=True)
            if data.shape[1] == 1:
                data = np.column_stack((data[:, 0], data[:, 0]))
            elif data.shape[1] > 2:
                data = data[:, :2]
            if sr != SAMPLE_RATE and data.shape[0] > 0:
                ratio = SAMPLE_RATE / float(sr)
                new_len = max(1, int(round(data.shape[0] * ratio)))
                x_old = np.linspace(0.0, 1.0, data.shape[0], endpoint=False)
                x_new = np.linspace(0.0, 1.0, new_len, endpoint=False)
                left = np.interp(x_new, x_old, data[:, 0])
                right = np.interp(x_new, x_old, data[:, 1])
                data = np.column_stack((left, right)).astype(np.float32)
            self._cache[path] = data
            return data
        except Exception as e:
            print(f"Error al decodificar sample {path}: {e}")
            return None

    def add_sample(self, name: str, path: str, shortcut: str = "") -> int:
        with self._lock:
            self.samples.append({"name": name, "path": path, "shortcut": shortcut})
            self._save_to_config()
            idx = len(self.samples) - 1
        # Pre-decodificar en segundo plano
        threading.Thread(target=self._decode_file, args=(path,), daemon=True).start()
        return idx

    def remove_sample(self, index: int) -> None:
        with self._lock:
            if 0 <= index < len(self.samples):
                self.samples.pop(index)
                self._save_to_config()

    def set_shortcut(self, index: int, shortcut: str) -> None:
        with self._lock:
            if 0 <= index < len(self.samples):
                self.samples[index]["shortcut"] = shortcut
                self._save_to_config()

    def play_sample(self, index: int) -> bool:
        with self._lock:
            if not (0 <= index < len(self.samples)):
                return False
            path = self.samples[index].get("path", "")
        audio = self._decode_file(path)
        if audio is None or audio.shape[0] == 0:
            return False
        with self._lock:
            self._active_voices.append([audio, 0])
        return True

    def stop_all(self) -> None:
        with self._lock:
            self._active_voices.clear()

    def read_chunk(self, num_frames: int) -> np.ndarray:
        out = np.zeros((num_frames, 2), dtype=np.float32)
        with self._lock:
            if not self._active_voices:
                return out
            still_active = []
            for voice in self._active_voices:
                arr, pos = voice
                rem = arr.shape[0] - pos
                if rem <= 0:
                    continue
                take = min(num_frames, rem)
                out[:take] += arr[pos : pos + take]
                if pos + take < arr.shape[0]:
                    voice[1] = pos + take
                    still_active.append(voice)
            self._active_voices = still_active
        return out


class AudioEngine:
    """
    Motor central de audio: sincroniza reproducción de música, micrófono,
    atenuación automática (ducking), monitoreo y transmisión en tiempo real.
    Desacopla la codificación de emisión en un hilo independiente para evitar dropouts.
    """

    def __init__(self, config):
        self.config = config
        self.player = TrackPlayer(on_track_end=self._on_track_ended, on_error=self._on_player_error)
        self.player.auto_normalize = bool(self.config.get("auto_normalize", True))
        self.player.set_fade(
            self.config.get("fade_enabled", True),
            self.config.get("fade_in_ms", 1500),
            self.config.get("fade_out_ms", 2000),
        )
        self.tandas_player = TrackPlayer(on_track_end=self._on_tanda_ended, on_error=self._on_player_error)
        self.mic = MicCapture(device=self.config.get("input_device"))
        self.mic_effects = MicEffectsProcessor(SAMPLE_RATE)
        self.mic_effects.load_settings(self.config.get("mic_effects", {}))

        # Grabación en vivo (Aircheck)
        self.is_recording: bool = False
        self._record_file: Optional[sf.SoundFile] = None
        self._record_lock = threading.Lock()

        # Vúmetro (niveles en dB)
        self.mic_level_db: float = -60.0
        self.music_level_db: float = -60.0
        self.master_level_db: float = -60.0

        # Historial de emisión y Auto-DJ
        self.broadcast_history: List[str] = []
        self._autodj_counter: int = 0

        # EQ Master y Detector de Silencios
        self.master_eq = MicEffectsProcessor(SAMPLE_RATE)
        self.master_eq.eq_enabled = bool(self.config.get("master_eq_enabled", False))
        self.master_eq.eq_low_db = 2.0
        self.master_eq.eq_high_db = 2.0
        self._silent_frames: int = 0
        self.soundboard = SoundboardEngine(self.config)
        self.pisadores = SoundboardEngine(self.config, config_key="pisadores_samples")
        self.encoder = Mp3Encoder(bitrate=int(self.config.get("icecast_bitrate", 128)))
        self.broadcaster = BroadcastManager(self.config, on_disconnect=self._on_broadcaster_disconnect)

        # Volúmenes
        self.music_volume: float = self.config.get("music_volume", 80) / 100.0
        self.tandas_volume: float = self.config.get("tandas_volume", 80) / 100.0
        self.soundboard_volume: float = self.config.get("soundboard_volume", 90) / 100.0
        self.mic_volume: float = (self.config.get("mic_volume", 100) / 100.0) * 1.5
        self.monitor_volume: float = self.config.get("monitor_volume", 80) / 100.0
        self.monitor_mic: bool = self.config.get("monitor_mic", False)

        # Atenuación automática (Auto-Ducking) y Modo Karaoke
        self.ducking_enabled: bool = self.config.get("ducking_enabled", True)
        self.ducking_level: float = self.config.get("ducking_level", 25) / 100.0
        self.karaoke_enabled: bool = self.config.get("karaoke_enabled", False)
        self.karaoke_level: float = self.config.get("karaoke_level", 15) / 100.0
        self._current_duck_factor: float = 1.0

        # Monitoreo local y reloj de audio
        self._monitor_stream: Optional[sd.OutputStream] = None
        self._fallback_running: bool = False
        self._fallback_thread: Optional[threading.Thread] = None
        self._is_running: bool = False
        self._lock = threading.Lock()

        # Cola y trabajador de codificación MP3 desacoplado
        self._broadcast_queue = queue.Queue(maxsize=40)
        self._encoding_thread: Optional[threading.Thread] = None

        # Medición de picos (VU Meter)
        self.peak_music: float = 0.0
        self.peak_mic: float = 0.0
        self.peak_master: float = 0.0

        # Callbacks para la interfaz
        self.on_status_change: Optional[Callable[[], None]] = None
        self.on_track_change: Optional[Callable[[], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None
        self.on_disconnect: Optional[Callable[[str], None]] = None

    def start(self) -> None:
        """Inicia el motor de audio, micrófono, hilo de codificación y reloj de mezcla."""
        if self._is_running:
            return

        self._is_running = True

        # Iniciar hilo de codificación MP3 desacoplado
        self._encoding_thread = threading.Thread(target=self._encoding_worker_loop, daemon=True)
        self._encoding_thread.start()

        # Iniciar captura de micrófono
        self.mic.start(self.config.get("input_device"))

        # Iniciar reloj de mezcla mediante OutputStream (monitoreo) o fallback
        self._start_output_monitor()

    def _start_output_monitor(self) -> None:
        """Abre el dispositivo de monitoreo local o inicia el reloj de software exclusivo."""
        # Detener fallback previo si existía para evitar reloj doble
        self._fallback_running = False

        out_dev = self.config.get("output_device")

        def _out_callback(outdata, frames, time_info, status):
            broadcast_mix, monitor_mix = self._process_mixing_block(frames)
            outdata[:] = monitor_mix

        try:
            self._monitor_stream = sd.OutputStream(
                samplerate=SAMPLE_RATE,
                device=out_dev,
                channels=2,
                blocksize=BLOCK_SIZE,
                dtype="float32",
                callback=_out_callback,
            )
            self._monitor_stream.start()
        except Exception as e:
            print(f"Aviso: Monitoreo por hardware no disponible ({e}). Usando reloj interno por software.")
            self._monitor_stream = None
            self._fallback_running = True
            self._fallback_thread = threading.Thread(target=self._software_clock_loop, daemon=True)
            self._fallback_thread.start()

    def _software_clock_loop(self) -> None:
        """Reloj de mezcla por software de alta precisión cuando no hay tarjeta de salida."""
        frame_duration = BLOCK_SIZE / float(SAMPLE_RATE)
        while self._is_running and self._fallback_running:
            t0 = time.perf_counter()
            self._process_mixing_block(BLOCK_SIZE)
            elapsed = time.perf_counter() - t0
            sleep_time = frame_duration - elapsed
            if sleep_time > 0.001:
                time.sleep(sleep_time)

    def _process_mixing_block(self, num_frames: int) -> Tuple[np.ndarray, np.ndarray]:
        """
        Núcleo de mezcla en tiempo real:
        Toma música, toma micrófono, aplica ducking, genera monitoreo y encola
        el bloque de emisión hacia el hilo de codificación sin bloquear.
        """
        # 1. Obtener audio de música, tandas, botonera y micrófono
        music_chunk = self.player.read_chunk(num_frames)
        tandas_chunk = self.tandas_player.read_chunk(num_frames)
        sb_chunk = self.soundboard.read_chunk(num_frames)
        pisadores_chunk = self.pisadores.read_chunk(num_frames)
        pisador_active = bool(self.pisadores._active_voices)
        mic_chunk = self.mic.read_chunk(num_frames)
        if self.mic.is_mic_open:
            mic_chunk = self.mic_effects.process(mic_chunk)

        # 2. Calcular atenuación automática suave (Karaoke o Ducking)
        if self.karaoke_enabled:
            target_duck = self.karaoke_level
        elif (self.mic.is_mic_open and self.ducking_enabled) or pisador_active:
            target_duck = self.ducking_level
        else:
            target_duck = 1.0
        self._current_duck_factor += (target_duck - self._current_duck_factor) * 0.15

        effective_music_gain = self.music_volume * self._current_duck_factor
        effective_tandas_gain = self.tandas_volume * self._current_duck_factor
        effective_mic_gain = self.mic_volume

        # 3. Mezcla maestra para emisión
        broadcast_mix = (
            (music_chunk * effective_music_gain)
            + (tandas_chunk * effective_tandas_gain)
            + (sb_chunk * self.soundboard_volume)
            + (pisadores_chunk * self.soundboard_volume)
            + (mic_chunk * effective_mic_gain)
        )
        broadcast_mix = np.clip(broadcast_mix, -1.0, 1.0)
        if self.master_eq.eq_enabled:
            broadcast_mix = self.master_eq.process(broadcast_mix)

        # Actualizar niveles de Vúmetro (dB)
        self.music_level_db = float(20.0 * np.log10(np.max(np.abs(music_chunk)) + 1e-6))
        self.mic_level_db = float(20.0 * np.log10(np.max(np.abs(mic_chunk)) + 1e-6))
        self.master_level_db = float(20.0 * np.log10(np.max(np.abs(broadcast_mix)) + 1e-6))

        # Detector de silencios al aire
        if self.broadcaster.is_broadcasting() and self.config.get("silence_detector_enabled", False):
            if self.master_level_db < -50.0:
                self._silent_frames += num_frames
                thresh_frames = int(SAMPLE_RATE * max(2, int(self.config.get("silence_threshold_sec", 5))))
                if self._silent_frames >= thresh_frames:
                    self._silent_frames = 0
                    if self.player.playlist:
                        threading.Thread(target=self.player.next_track, daemon=True).start()
            else:
                self._silent_frames = 0

        # Grabar mezcla final si la grabación está activa
        if self.is_recording:
            with self._record_lock:
                if self._record_file is not None:
                    try:
                        self._record_file.write(broadcast_mix)
                    except Exception:
                        pass

        # 4. Encolar para codificación MP3 desacoplada si hay emisión activa
        if self.broadcaster.is_broadcasting():
            try:
                if self._broadcast_queue.full():
                    try:
                        self._broadcast_queue.get_nowait()
                    except queue.Empty:
                        pass
                self._broadcast_queue.put_nowait(broadcast_mix.copy())
            except Exception:
                pass

        # 5. Mezcla de monitoreo local en auriculares
        if self.monitor_mic:
            monitor_raw = (
                music_chunk * self.music_volume
                + tandas_chunk * self.tandas_volume
                + sb_chunk * self.soundboard_volume
                + pisadores_chunk * self.soundboard_volume
                + mic_chunk * self.mic_volume
            )
        else:
            monitor_raw = (
                music_chunk * self.music_volume
                + tandas_chunk * self.tandas_volume
                + sb_chunk * self.soundboard_volume
                + pisadores_chunk * self.soundboard_volume
            )

        monitor_mix = np.clip(monitor_raw * self.monitor_volume, -1.0, 1.0)

        # 6. Actualizar picos VU
        try:
            self.peak_music = float(np.max(np.abs(music_chunk + tandas_chunk)))
            self.peak_mic = float(np.max(np.abs(mic_chunk)))
            self.peak_master = float(np.max(np.abs(broadcast_mix)))
        except Exception:
            pass

        return broadcast_mix, monitor_mix

    def _encoding_worker_loop(self) -> None:
        """Hilo en segundo plano dedicado a codificar MP3 y enviar datos de red sin congelar el audio."""
        while self._is_running:
            try:
                pcm_chunk = self._broadcast_queue.get(timeout=0.2)
                if pcm_chunk is None:
                    break
                if self.broadcaster.is_broadcasting():
                    mp3_chunk = self.encoder.encode(pcm_chunk)
                    if mp3_chunk:
                        self.broadcaster.send_mp3(mp3_chunk)
            except queue.Empty:
                continue
            except Exception as e:
                print(f"Error en hilo de codificación MP3: {e}")

    def _on_track_ended(self) -> None:
        """Disparado al terminar una canción."""
        if 0 <= self.player.current_index < len(self.player.playlist):
            track_name = os.path.basename(self.player.playlist[self.player.current_index])
            self.log_history(f"Música: {track_name}")
        if self.config.get("autodj_enabled", False) and self.tandas_player.playlist:
            self._autodj_counter += 1
            every_n = max(1, int(self.config.get("autodj_every_n", 3)))
            if self._autodj_counter >= every_n:
                self._autodj_counter = 0
                self.tandas_player.play()
        if self.on_track_change:
            try:
                self.on_track_change()
            except Exception:
                pass

    def log_history(self, entry: str) -> None:
        from datetime import datetime
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.broadcast_history.append(f"[{ts}] {entry}")

    def start_recording(self, filepath: str) -> bool:
        with self._record_lock:
            if self.is_recording:
                return True
            try:
                self._record_file = sf.SoundFile(filepath, mode="w", samplerate=SAMPLE_RATE, channels=2, subtype="PCM_16")
                self.is_recording = True
                return True
            except Exception as e:
                print(f"Error al iniciar grabación: {e}")
                self._record_file = None
                self.is_recording = False
                return False

    def stop_recording(self) -> None:
        with self._record_lock:
            self.is_recording = False
            if self._record_file is not None:
                try:
                    self._record_file.close()
                except Exception:
                    pass
                self._record_file = None

    def _on_player_error(self, message: str) -> None:
        """Disparado ante un error de lectura de archivo."""
        if self.on_error:
            try:
                self.on_error(message)
            except Exception:
                pass

    def _on_broadcaster_disconnect(self, reason: str) -> None:
        """Disparado si la conexión con el servidor cae inesperadamente."""
        if self.on_disconnect:
            try:
                self.on_disconnect(reason)
            except Exception:
                pass

    # --- Controles de Volumen ---

    def _on_tanda_ended(self) -> None:
        """Disparado cuando termina una pista de tandas."""
        cb = getattr(self, "on_tanda_change", None)
        if cb:
            try:
                cb()
            except Exception:
                pass

    def set_music_volume(self, percent: int) -> None:
        """Ajusta el volumen de música (0 a 100%)."""
        clamped = max(0, min(100, int(percent)))
        self.music_volume = clamped / 100.0
        self.config.set("music_volume", clamped)

    def set_tandas_volume(self, percent: int) -> None:
        """Ajusta el volumen de tandas (0 a 100%)."""
        clamped = max(0, min(100, int(percent)))
        self.tandas_volume = clamped / 100.0
        self.config.set("tandas_volume", clamped)

    def set_karaoke(self, enabled: bool) -> None:
        self.karaoke_enabled = bool(enabled)
        self.config.set("karaoke_enabled", self.karaoke_enabled)

    def set_soundboard_volume(self, percent: int) -> None:
        clamped = max(0, min(100, percent))
        self.soundboard_volume = clamped / 100.0
        self.config.set("soundboard_volume", clamped)

    def set_mic_volume(self, percent: int) -> None:
        """Ajusta el volumen del micrófono (0 a 150%)."""
        clamped = max(0, min(150, int(percent)))
        self.mic_volume = (clamped / 100.0) * 1.5
        self.config.set("mic_volume", clamped)

    def set_monitor_volume(self, percent: int) -> None:
        """Ajusta el volumen de monitoreo local (0 a 100%)."""
        clamped = max(0, min(100, int(percent)))
        self.monitor_volume = clamped / 100.0
        self.config.set("monitor_volume", clamped)

    def set_monitor_mic(self, enable: bool) -> None:
        """Activa o desactiva la auto-escucha del micrófono en monitoreo."""
        self.monitor_mic = bool(enable)
        self.config.set("monitor_mic", self.monitor_mic)

    def set_ducking(self, enable: bool, level: Optional[int] = None) -> None:
        """Activa o desactiva la atenuación automática de música."""
        self.ducking_enabled = bool(enable)
        self.config.set("ducking_enabled", self.ducking_enabled)
        if level is not None:
            clamped = max(0, min(100, int(level)))
            self.ducking_level = clamped / 100.0
            self.config.set("ducking_level", clamped)

    # --- Control de Transmisión ---

    def toggle_broadcast(self) -> Tuple[bool, str, List[str]]:
        """Inicia o detiene la emisión de radio."""
        if self.broadcaster.is_broadcasting():
            self.broadcaster.stop_broadcast()
            # Vaciar restos de la cola de emisión
            while not self._broadcast_queue.empty():
                try:
                    self._broadcast_queue.get_nowait()
                except queue.Empty:
                    break
            return False, "Emisión detenida", []
        else:
            self.encoder.reset(bitrate=int(self.config.get("icecast_bitrate", 128)))
            success, msg, urls = self.broadcaster.start_broadcast()
            return success, msg, urls

    # --- Control de Micrófono ---

    def toggle_mic(self) -> bool:
        """Abre o silencia el micrófono."""
        return self.mic.toggle_mic()

    def set_devices(self, input_dev: Optional[Any], output_dev: Optional[Any]) -> None:
        """Cambia los dispositivos de entrada (micrófono) y salida (monitoreo)."""
        self.config.set("input_device", input_dev)
        self.config.set("output_device", output_dev)
        self.mic.start(input_dev)
        if self._monitor_stream:
            try:
                self._monitor_stream.stop()
                self._monitor_stream.close()
            except Exception:
                pass
            self._monitor_stream = None
        self._start_output_monitor()

    def stop(self) -> None:
        """Detiene todo el motor de audio, transmisiones e hilos de trabajo de forma limpia."""
        self._is_running = False
        self._fallback_running = False

        if self.broadcaster.is_broadcasting():
            self.broadcaster.stop_broadcast()

        try:
            self._broadcast_queue.put_nowait(None)
        except Exception:
            pass

        self.player.stop()
        self.tandas_player.stop()
        self.mic.stop()

        if self._monitor_stream:
            try:
                self._monitor_stream.stop()
                self._monitor_stream.close()
            except Exception:
                pass
            self._monitor_stream = None
