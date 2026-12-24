"""
Diálogo accesible para selección de dispositivos de entrada (Micrófono)
y salida (Monitoreo local en auriculares) con pruebas sonoras integradas.
"""

import wx
import sounddevice as sd
import numpy as np
import threading
import time
from ..accessibility import setup_accessible_control, get_speaker


class DevicesDialog(wx.Dialog):
    """Diálogo accesible para configurar tarjetas de sonido y dispositivos de audio."""

    def __init__(self, parent, config, audio_engine):
        super().__init__(parent, title="Dispositivos de Audio y Tarjetas de Sonido", style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self.config = config
        self.audio_engine = audio_engine
        self.speaker = get_speaker()

        self.input_devices = []   # (dev_id, display_name)
        self.output_devices = []  # (dev_id, display_name)
        self._is_testing_mic = False

        self.InitUI()
        self.SetMinSize((500, 420))
        self.CentreOnParent()

    def InitUI(self):
        panel = wx.Panel(self)
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        self._query_audio_devices()

        # 1. Micrófono (Entrada)
        mic_box = wx.StaticBox(panel, label="&Micrófono (Dispositivo de Entrada)")
        mic_sizer = wx.StaticBoxSizer(mic_box, wx.VERTICAL)

        self.cb_input = wx.Choice(mic_box, choices=[d[1] for d in self.input_devices])
        setup_accessible_control(self.cb_input, "Dispositivo de micrófono de entrada", "Selecciona el micrófono utilizado para hablar en la radio.")

        current_input = self.config.get("input_device")
        input_sel = 0
        if current_input is not None:
            for idx, (dev_id, _) in enumerate(self.input_devices):
                if dev_id == current_input:
                    input_sel = idx
                    break
        self.cb_input.SetSelection(input_sel)
        mic_sizer.Add(self.cb_input, 0, wx.EXPAND | wx.ALL, 5)

        # Botón para probar micrófono (grabar y reproducir 2 segundos)
        self.btn_test_mic = wx.Button(mic_box, label="&Probar micrófono (Grabar y escuchar 2 segundos)")
        setup_accessible_control(
            self.btn_test_mic,
            "Probar micrófono",
            "Graba 2 segundos de tu voz y la reproduce en los auriculares para verificar tu sonido."
        )
        mic_sizer.Add(self.btn_test_mic, 0, wx.ALL, 5)
        main_sizer.Add(mic_sizer, 0, wx.EXPAND | wx.ALL, 10)

        # 2. Monitoreo (Salida)
        out_box = wx.StaticBox(panel, label="&Monitoreo Local (Auriculares o Altavoces)")
        out_sizer = wx.StaticBoxSizer(out_box, wx.VERTICAL)

        self.cb_output = wx.Choice(out_box, choices=[d[1] for d in self.output_devices])
        setup_accessible_control(self.cb_output, "Dispositivo de monitoreo de salida", "Selecciona por dónde deseas escuchar la música y retorno.")

        current_output = self.config.get("output_device")
        output_sel = 0
        if current_output is not None:
            for idx, (dev_id, _) in enumerate(self.output_devices):
                if dev_id == current_output:
                    output_sel = idx
                    break
        self.cb_output.SetSelection(output_sel)
        out_sizer.Add(self.cb_output, 0, wx.EXPAND | wx.ALL, 5)

        # Botón de prueba de salida
        self.btn_test = wx.Button(out_box, label="Probar &auriculares (Tono de prueba)")
        setup_accessible_control(self.btn_test, "Probar salida de auriculares", "Reproduce un breve tono agradable en el dispositivo de salida seleccionado.")
        out_sizer.Add(self.btn_test, 0, wx.ALL, 5)

        main_sizer.Add(out_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # 3. Botones Guardar / Cancelar
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_save = wx.Button(panel, wx.ID_OK, label="&Guardar y aplicar")
        self.btn_cancel = wx.Button(panel, wx.ID_CANCEL, label="&Cancelar")

        setup_accessible_control(self.btn_save, "Guardar y aplicar", "Guarda los dispositivos y reinicia los canales de audio.")
        setup_accessible_control(self.btn_cancel, "Cancelar", "Cierra sin guardar cambios.")

        btn_sizer.AddStretchSpacer()
        btn_sizer.Add(self.btn_save, 0, wx.RIGHT, 10)
        btn_sizer.Add(self.btn_cancel, 0)
        main_sizer.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 10)

        panel.SetSizer(main_sizer)

        # Eventos
        self.btn_test.Bind(wx.EVT_BUTTON, self.OnTestAudio)
        self.btn_test_mic.Bind(wx.EVT_BUTTON, self.OnTestMic)
        self.btn_save.Bind(wx.EVT_BUTTON, self.OnSave)

    def _query_audio_devices(self):
        """Consulta todos los dispositivos de sonido disponibles en el sistema."""
        self.input_devices = [(None, "(Predeterminado del sistema)")]
        self.output_devices = [(None, "(Predeterminado del sistema)")]

        try:
            hostapis = sd.query_hostapis()
            devices = sd.query_devices()
            for idx, d in enumerate(devices):
                name = d.get("name", f"Dispositivo {idx}")
                max_in = d.get("max_input_channels", 0)
                max_out = d.get("max_output_channels", 0)
                ha_idx = d.get("hostapi", -1)
                ha_name = (
                    hostapis[ha_idx].get("name", "")
                    if 0 <= ha_idx < len(hostapis)
                    else ""
                )
                prefix = f"[{ha_name}] " if ha_name else ""

                if max_in > 0:
                    self.input_devices.append((idx, f"{prefix}{name} (Entradas: {max_in})"))
                if max_out > 0:
                    self.output_devices.append((idx, f"{prefix}{name} (Salidas: {max_out})"))
        except Exception as e:
            print(f"Error al consultar dispositivos de sonido: {e}")

    def OnTestAudio(self, event):
        """Reproduce un breve tono de prueba en el dispositivo de salida seleccionado."""
        sel = self.cb_output.GetSelection()
        if 0 <= sel < len(self.output_devices):
            out_dev = self.output_devices[sel][0]
            try:
                sr = 44100
                duration = 0.4
                t = np.linspace(0, duration, int(sr * duration), False)
                tone = (np.sin(2 * np.pi * 523.25 * t) * 0.25).astype(np.float32)
                envelope = np.ones_like(tone)
                fade_len = int(sr * 0.05)
                envelope[:fade_len] = np.linspace(0, 1, fade_len)
                envelope[-fade_len:] = np.linspace(1, 0, fade_len)
                tone *= envelope
                stereo_tone = np.column_stack((tone, tone))

                sd.play(stereo_tone, samplerate=sr, device=out_dev)
                self.speaker.announce("Reproduciendo tono de prueba en la salida seleccionada")
            except Exception as e:
                self.speaker.announce(f"Error al probar salida de audio: {e}", sound_cue="error")

    def OnTestMic(self, event):
        """Graba 2 segundos del micrófono seleccionado y los reproduce para comprobar el retorno."""
        if self._is_testing_mic:
            return

        in_sel = self.cb_input.GetSelection()
        out_sel = self.cb_output.GetSelection()

        in_dev = self.input_devices[in_sel][0] if 0 <= in_sel < len(self.input_devices) else None
        out_dev = self.output_devices[out_sel][0] if 0 <= out_sel < len(self.output_devices) else None

        self._is_testing_mic = True
        self.btn_test_mic.Enable(False)

        def _test_routine():
            try:
                sr = 44100
                duration = 2.0
                self.speaker.announce("Iniciando prueba. Habla al micrófono ahora...", sound_cue="mic_on")
                time.sleep(0.3)

                recorded = sd.rec(int(duration * sr), samplerate=sr, channels=1, dtype='float32', device=in_dev)
                sd.wait()

                self.speaker.announce("Reproduciendo tu voz grabada en los auriculares...")
                time.sleep(0.3)
                stereo_rec = np.column_stack((recorded[:, 0], recorded[:, 0]))
                sd.play(stereo_rec, samplerate=sr, device=out_dev)
                sd.wait()
                self.speaker.announce("Prueba de micrófono completada con éxito", sound_cue="success")
            except Exception as e:
                self.speaker.announce(f"Error durante la prueba de micrófono: {e}", sound_cue="error")
            finally:
                self._is_testing_mic = False
                wx.CallAfter(self.btn_test_mic.Enable, True)

        threading.Thread(target=_test_routine, daemon=True).start()

    def OnSave(self, event):
        in_sel = self.cb_input.GetSelection()
        out_sel = self.cb_output.GetSelection()

        selected_in = self.input_devices[in_sel][0] if 0 <= in_sel < len(self.input_devices) else None
        selected_out = self.output_devices[out_sel][0] if 0 <= out_sel < len(self.output_devices) else None

        self.audio_engine.set_devices(selected_in, selected_out)
        self.speaker.announce("Dispositivos de audio actualizados correctamente", sound_cue="success")
        self.EndModal(wx.ID_OK)
