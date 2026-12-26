"""
Procesador de efectos en tiempo real para micrófono (EQ 3 bandas, Compresor, Reverb).
Implementado con NumPy puro para baja latencia sin dependencias externas adicionales.
"""

import threading
import numpy as np
from typing import Dict, Any


class MicEffectsProcessor:
    """Procesa bloques estéreo float32 (num_frames, 2) en tiempo real."""

    def __init__(self, sample_rate: int = 44100):
        self.sample_rate = sample_rate
        self._lock = threading.Lock()

        # Configuración por defecto
        self.gain_enabled: bool = False
        self.gain_db: float = 0.0              # -12 a +24 dB

        self.gate_enabled: bool = False
        self.gate_threshold_db: float = -45.0  # -80 a -10 dB
        self.gate_release_ms: float = 150.0    # 20 a 500 ms
        self._gate_gain: float = 1.0

        self.eq_enabled: bool = False
        self.eq_low_db: float = 0.0    # -12 a +12 dB
        self.eq_mid_db: float = 0.0    # -12 a +12 dB
        self.eq_high_db: float = 0.0   # -12 a +12 dB

        self.comp_enabled: bool = False
        self.comp_threshold_db: float = -18.0  # -40 a 0 dB
        self.comp_ratio: float = 4.0           # 1.0 a 12.0
        self.comp_makeup_db: float = 4.0       # 0 a 18 dB

        self.delay_enabled: bool = False
        self.delay_time_ms: float = 250.0      # 50 a 1000 ms
        self.delay_feedback: float = 0.35      # 0.0 a 0.85
        self.delay_mix: float = 0.25           # 0.0 a 1.0

        self.reverb_enabled: bool = False
        self.reverb_mix: float = 0.25          # 0.0 a 1.0
        self.reverb_decay: float = 0.45        # 0.1 a 0.85

        self.limiter_enabled: bool = False
        self.limiter_ceiling_db: float = -1.0  # -12 a 0 dB

        # Estado interno de filtros EQ (2 canales)
        self._lp_state = np.zeros(2, dtype=np.float32)
        self._hp_state = np.zeros(2, dtype=np.float32)
        self._hp_prev_in = np.zeros(2, dtype=np.float32)

        # Estado interno del compresor y limitador
        self._comp_env: float = 0.0
        self._lim_env: float = 0.0

        # Buffer circular para delay (máx 1.2s)
        self._dly_buf_len = int(self.sample_rate * 1.2)
        self._dly_buf = np.zeros((self._dly_buf_len, 2), dtype=np.float32)
        self._dly_pos: int = 0

        # Buffer circular para reverb multi-tap (máx ~0.5s)
        self._rev_buf_len = int(self.sample_rate * 0.5)
        self._rev_buf = np.zeros((self._rev_buf_len, 2), dtype=np.float32)
        self._rev_pos: int = 0
        # Taps en muestras (aprox 29ms, 43ms, 61ms, 83ms)
        self._rev_taps = [
            int(self.sample_rate * 0.029),
            int(self.sample_rate * 0.043),
            int(self.sample_rate * 0.061),
            int(self.sample_rate * 0.083),
        ]

    def load_settings(self, cfg: Dict[str, Any]) -> None:
        """Carga parámetros desde un diccionario de configuración."""
        with self._lock:
            self.gain_enabled = bool(cfg.get("gain_enabled", False))
            self.gain_db = float(np.clip(cfg.get("gain_db", 0.0), -12.0, 24.0))

            self.gate_enabled = bool(cfg.get("gate_enabled", False))
            self.gate_threshold_db = float(np.clip(cfg.get("gate_threshold_db", -45.0), -80.0, -10.0))
            self.gate_release_ms = float(np.clip(cfg.get("gate_release_ms", 150.0), 20.0, 500.0))

            self.eq_enabled = bool(cfg.get("eq_enabled", False))
            self.eq_low_db = float(cfg.get("eq_low_db", 0.0))
            self.eq_mid_db = float(cfg.get("eq_mid_db", 0.0))
            self.eq_high_db = float(cfg.get("eq_high_db", 0.0))

            self.comp_enabled = bool(cfg.get("comp_enabled", False))
            self.comp_threshold_db = float(cfg.get("comp_threshold_db", -18.0))
            self.comp_ratio = max(1.0, float(cfg.get("comp_ratio", 4.0)))
            self.comp_makeup_db = float(cfg.get("comp_makeup_db", 4.0))

            self.delay_enabled = bool(cfg.get("delay_enabled", False))
            self.delay_time_ms = float(np.clip(cfg.get("delay_time_ms", 250.0), 50.0, 1000.0))
            self.delay_feedback = float(np.clip(cfg.get("delay_feedback", 0.35), 0.0, 0.85))
            self.delay_mix = float(np.clip(cfg.get("delay_mix", 0.25), 0.0, 1.0))

            self.reverb_enabled = bool(cfg.get("reverb_enabled", False))
            self.reverb_mix = float(np.clip(cfg.get("reverb_mix", 0.25), 0.0, 1.0))
            self.reverb_decay = float(np.clip(cfg.get("reverb_decay", 0.45), 0.05, 0.85))

            self.limiter_enabled = bool(cfg.get("limiter_enabled", False))
            self.limiter_ceiling_db = float(np.clip(cfg.get("limiter_ceiling_db", -1.0), -12.0, 0.0))

    def get_settings(self) -> Dict[str, Any]:
        """Devuelve la configuración actual como diccionario."""
        with self._lock:
            return {
                "gain_enabled": self.gain_enabled,
                "gain_db": self.gain_db,
                "gate_enabled": self.gate_enabled,
                "gate_threshold_db": self.gate_threshold_db,
                "gate_release_ms": self.gate_release_ms,
                "eq_enabled": self.eq_enabled,
                "eq_low_db": self.eq_low_db,
                "eq_mid_db": self.eq_mid_db,
                "eq_high_db": self.eq_high_db,
                "comp_enabled": self.comp_enabled,
                "comp_threshold_db": self.comp_threshold_db,
                "comp_ratio": self.comp_ratio,
                "comp_makeup_db": self.comp_makeup_db,
                "delay_enabled": self.delay_enabled,
                "delay_time_ms": self.delay_time_ms,
                "delay_feedback": self.delay_feedback,
                "delay_mix": self.delay_mix,
                "reverb_enabled": self.reverb_enabled,
                "reverb_mix": self.reverb_mix,
                "reverb_decay": self.reverb_decay,
                "limiter_enabled": self.limiter_enabled,
                "limiter_ceiling_db": self.limiter_ceiling_db,
            }

    def process(self, chunk: np.ndarray) -> np.ndarray:
        """Aplica Ganancia -> EQ -> Compresor -> Delay -> Reverb -> Limitador al bloque de audio."""
        if chunk.size == 0:
            return chunk

        with self._lock:
            if not (
                self.gain_enabled
                or self.gate_enabled
                or self.eq_enabled
                or self.comp_enabled
                or self.delay_enabled
                or self.reverb_enabled
                or self.limiter_enabled
            ):
                return chunk

            out = chunk.astype(np.float32, copy=True)

            if self.gain_enabled:
                out *= 10.0 ** (self.gain_db / 20.0)

            if self.gate_enabled:
                out = self._apply_noise_gate(out)

            if self.eq_enabled:
                out = self._apply_eq(out)

            if self.comp_enabled:
                out = self._apply_compressor(out)

            if self.delay_enabled:
                out = self._apply_delay(out)

            if self.reverb_enabled:
                out = self._apply_reverb(out)

            if self.limiter_enabled:
                out = self._apply_limiter(out)

            return np.clip(out, -1.0, 1.0)

    def _apply_eq(self, data: np.ndarray) -> np.ndarray:
        """Ecualizador de 3 bandas mediante cruce simple pasa-bajos / pasa-altos."""
        low_gain = 10.0 ** (self.eq_low_db / 20.0)
        mid_gain = 10.0 ** (self.eq_mid_db / 20.0)
        high_gain = 10.0 ** (self.eq_high_db / 20.0)

        # Coeficientes aproximados para ~250 Hz (LP) y ~3500 Hz (HP)
        alpha_lp = 0.035
        alpha_hp = 0.60

        n = data.shape[0]
        low_band = np.empty_like(data)
        high_band = np.empty_like(data)

        lp = self._lp_state
        hp = self._hp_state
        hp_prev = self._hp_prev_in

        for i in range(n):
            x = data[i]
            lp = lp + alpha_lp * (x - lp)
            low_band[i] = lp

            hp = alpha_hp * (hp + x - hp_prev)
            hp_prev = x
            high_band[i] = hp

        self._lp_state = lp
        self._hp_state = hp
        self._hp_prev_in = hp_prev

        mid_band = data - low_band - high_band
        return (low_band * low_gain) + (mid_band * mid_gain) + (high_band * high_gain)

    def _apply_compressor(self, data: np.ndarray) -> np.ndarray:
        """Compresor dinámico con seguidor de envolvente."""
        thresh_lin = 10.0 ** (self.comp_threshold_db / 20.0)
        makeup_lin = 10.0 ** (self.comp_makeup_db / 20.0)
        ratio = max(1.0, self.comp_ratio)

        # Ataque rápido (~5ms) y relajación suave (~100ms)
        att = 0.005
        rel = 0.0005

        env = self._comp_env
        n = data.shape[0]
        gains = np.empty(n, dtype=np.float32)

        mono_abs = np.max(np.abs(data), axis=1)
        for i in range(n):
            level = float(mono_abs[i])
            if level > env:
                env += att * (level - env)
            else:
                env += rel * (level - env)

            if env > thresh_lin and env > 1e-6:
                over_db = 20.0 * np.log10(env / thresh_lin)
                reduced_db = over_db * (1.0 - 1.0 / ratio)
                gains[i] = 10.0 ** (-reduced_db / 20.0)
            else:
                gains[i] = 1.0

        self._comp_env = env
        return data * gains[:, np.newaxis] * makeup_lin

    def _apply_reverb(self, data: np.ndarray) -> np.ndarray:
        """Reverb estéreo ligero basado en buffer circular multi-tap."""
        n = data.shape[0]
        buf = self._rev_buf
        buf_len = self._rev_buf_len
        pos = self._rev_pos
        decay = self.reverb_decay
        mix = self.reverb_mix

        wet = np.zeros_like(data)
        for i in range(n):
            tap_sum = np.zeros(2, dtype=np.float32)
            for t_idx, tap in enumerate(self._rev_taps):
                r_pos = (pos - tap) % buf_len
                # Alternar peso L/R ligeramente para sensación estéreo
                w = decay * (0.75 ** t_idx)
                tap_sum += buf[r_pos] * w

            buf[pos] = data[i] + tap_sum * 0.35
            wet[i] = tap_sum
            pos = (pos + 1) % buf_len

        self._rev_pos = pos
        return data * (1.0 - mix) + wet * mix

    def _apply_delay(self, data: np.ndarray) -> np.ndarray:
        """Delay estéreo vectorizado con tiempo en ms, feedback y mezcla."""
        n = data.shape[0]
        buf = self._dly_buf
        buf_len = self._dly_buf_len
        pos = self._dly_pos
        delay_samples = max(1, min(buf_len - 1, int(self.sample_rate * self.delay_time_ms / 1000.0)))
        fb = self.delay_feedback
        mix = self.delay_mix

        if delay_samples >= n:
            idx_w = (pos + np.arange(n)) % buf_len
            idx_r = (pos - delay_samples + np.arange(n)) % buf_len
            wet = buf[idx_r].copy()
            buf[idx_w] = data + wet * fb
            self._dly_pos = (pos + n) % buf_len
            return data * (1.0 - mix) + wet * mix

        wet = np.empty_like(data)
        for i in range(n):
            r_pos = (pos - delay_samples) % buf_len
            delayed = buf[r_pos]
            buf[pos] = data[i] + delayed * fb
            wet[i] = delayed
            pos = (pos + 1) % buf_len

        self._dly_pos = pos
        return data * (1.0 - mix) + wet * mix

    def _apply_noise_gate(self, data: np.ndarray) -> np.ndarray:
        """Puerta de ruido (Noise Gate) con ataque rápido y release suave."""
        rms = float(np.sqrt(np.mean(data * data) + 1e-12))
        db = 20.0 * np.log10(rms + 1e-12)
        target_gain = 1.0 if db >= self.gate_threshold_db else 0.0

        num_frames = len(data)
        if target_gain > self._gate_gain:
            # Ataque rápido (aprox 5 ms) para no cortar el inicio de la voz
            step = num_frames / max(1.0, self.sample_rate * 0.005)
            new_gain = min(1.0, self._gate_gain + step)
        else:
            # Release suave según gate_release_ms
            rel_sec = max(0.02, self.gate_release_ms / 1000.0)
            step = num_frames / max(1.0, self.sample_rate * rel_sec)
            new_gain = max(0.0, self._gate_gain - step)

        if new_gain == self._gate_gain:
            if new_gain == 0.0:
                return np.zeros_like(data)
            return data * new_gain

        envelope = np.linspace(self._gate_gain, new_gain, num_frames, dtype=np.float32)
        self._gate_gain = new_gain
        return data * envelope[:, np.newaxis]

    def _apply_limiter(self, data: np.ndarray) -> np.ndarray:
        """Limitador de picos con ataque ultrarrápido para evitar saturación."""
        ceiling_lin = 10.0 ** (self.limiter_ceiling_db / 20.0)
        att = 0.25
        rel = 0.002

        env = self._lim_env
        n = data.shape[0]
        gains = np.empty(n, dtype=np.float32)
        mono_abs = np.max(np.abs(data), axis=1)

        for i in range(n):
            level = float(mono_abs[i])
            if level > env:
                env += att * (level - env)
            else:
                env += rel * (level - env)

            if env > ceiling_lin and env > 1e-6:
                gains[i] = ceiling_lin / env
            else:
                gains[i] = 1.0

        self._lim_env = env
        return np.clip(data * gains[:, np.newaxis], -ceiling_lin, ceiling_lin)
