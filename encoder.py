"""
Codificador MP3 en tiempo real utilizando lameenc.
Convierte bloques de audio PCM (float32 o int16) en flujo MP3 comprimido para emisión.
"""

import threading
import numpy as np
import lameenc


class Mp3Encoder:
    """Codificador de audio PCM a MP3 de alto rendimiento para streaming continuo."""

    def __init__(self, bitrate: int = 128, sample_rate: int = 44100, channels: int = 2):
        self.bitrate = bitrate
        self.sample_rate = sample_rate
        self.channels = channels
        self._lock = threading.Lock()
        self._encoder = None
        self._init_encoder()

    def _init_encoder(self) -> None:
        """Inicializa una nueva instancia de codificador LAME."""
        enc = lameenc.Encoder()
        enc.set_bit_rate(self.bitrate)
        enc.set_in_sample_rate(self.sample_rate)
        enc.set_channels(self.channels)
        enc.set_quality(2)  # 2 = Muy alta calidad y buen rendimiento
        self._encoder = enc

    def encode(self, pcm_data: np.ndarray) -> bytes:
        """
        Codifica un bloque de muestras float32 (rango -1.0 a 1.0) o int16 a bytes MP3.
        Esperado: matriz NumPy de 2 canales.
        """
        if pcm_data is None or len(pcm_data) == 0:
            return b""

        with self._lock:
            # Asegurar formato int16 entrelazado
            if pcm_data.dtype != np.int16:
                int16_data = np.clip(pcm_data * 32767.0, -32768.0, 32767.0).astype(np.int16).tobytes()
            else:
                int16_data = pcm_data.tobytes()

            try:
                return self._encoder.encode(int16_data)
            except Exception as e:
                print(f"Error al codificar MP3: {e}")
                return b""

    def flush(self) -> bytes:
        """Extrae los últimos bytes acumulados en el búfer del codificador."""
        with self._lock:
            try:
                return self._encoder.flush()
            except Exception:
                return b""

    def reset(self, bitrate: int = None) -> None:
        """Reinicia el codificador para iniciar una nueva transmisión."""
        with self._lock:
            if bitrate:
                self.bitrate = bitrate
            self._init_encoder()
