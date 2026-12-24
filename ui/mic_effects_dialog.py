"""
Diálogo accesible de configuración de efectos de micrófono en tiempo real:
Ecualizador de 3 bandas, Compresor y Reverb.
"""

import wx
from ..accessibility import get_speaker, setup_accessible_control


class MicEffectsDialog(wx.Dialog):
    """Diálogo para ajustar efectos del micrófono en tiempo real."""

    def __init__(self, parent, engine, config):
        super().__init__(parent, title="Efectos de Micrófono (Tiempo Real)", size=(500, 640))
        self.engine = engine
        self.config = config
        self.speaker = get_speaker()
        self.effects = self.engine.mic_effects

        self._build_ui()
        self.CenterOnParent()

    def _build_ui(self):
        panel = wx.ScrolledWindow(self, style=wx.VSCROLL)
        panel.SetScrollRate(0, 20)
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # -------------------------------------------------------------
        # 0. Ganancia de Entrada (Pre-Gain)
        # -------------------------------------------------------------
        box_gain = wx.StaticBox(panel, label="&Ganancia de Micrófono")
        sizer_gain = wx.StaticBoxSizer(box_gain, wx.VERTICAL)

        self.chk_gain = wx.CheckBox(box_gain, label="Activar &Ganancia")
        self.chk_gain.SetValue(self.effects.gain_enabled)
        setup_accessible_control(self.chk_gain, "Activar Ganancia", "Ajusta el nivel de entrada del micrófono antes de los efectos.")
        sizer_gain.Add(self.chk_gain, 0, wx.ALL, 5)

        grid_gain = wx.FlexGridSizer(1, 3, 5, 8)
        grid_gain.AddGrowableCol(1, 1)
        self.sld_gain_db, self.lbl_gain_db = self._add_slider_row(
            box_gain, grid_gain, "Nivel (dB):", -12, 24, int(round(self.effects.gain_db)), "dB"
        )
        sizer_gain.Add(grid_gain, 0, wx.EXPAND | wx.ALL, 5)
        main_sizer.Add(sizer_gain, 0, wx.EXPAND | wx.ALL, 8)

        # -------------------------------------------------------------
        # 0.5. Puerta de Ruido (Noise Gate)
        # -------------------------------------------------------------
        box_gate = wx.StaticBox(panel, label="Puerta de &Ruido (Noise Gate)")
        sizer_gate = wx.StaticBoxSizer(box_gate, wx.VERTICAL)

        self.chk_gate = wx.CheckBox(box_gate, label="Activar &Noise Gate")
        self.chk_gate.SetValue(self.effects.gate_enabled)
        setup_accessible_control(
            self.chk_gate,
            "Activar Noise Gate",
            "Silencia el micrófono cuando el nivel está por debajo del umbral para eliminar ruido de fondo.",
        )
        sizer_gate.Add(self.chk_gate, 0, wx.ALL, 5)

        grid_gate = wx.FlexGridSizer(2, 3, 5, 8)
        grid_gate.AddGrowableCol(1, 1)
        self.sld_gate_thresh, self.lbl_gate_thresh = self._add_slider_row(
            box_gate, grid_gate, "Umbral (dB):", -80, -10, int(round(self.effects.gate_threshold_db)), "dB"
        )
        self.sld_gate_rel, self.lbl_gate_rel = self._add_slider_row(
            box_gate, grid_gate, "Release (ms):", 20, 500, int(round(self.effects.gate_release_ms)), "ms"
        )
        sizer_gate.Add(grid_gate, 0, wx.EXPAND | wx.ALL, 5)
        main_sizer.Add(sizer_gate, 0, wx.EXPAND | wx.ALL, 8)

        # -------------------------------------------------------------
        # 1. Ecualizador de 3 Bandas
        # -------------------------------------------------------------
        box_eq = wx.StaticBox(panel, label="&Ecualizador de 3 Bandas")
        sizer_eq = wx.StaticBoxSizer(box_eq, wx.VERTICAL)

        self.chk_eq = wx.CheckBox(box_eq, label="Activar &Ecualizador")
        self.chk_eq.SetValue(self.effects.eq_enabled)
        setup_accessible_control(self.chk_eq, "Activar Ecualizador", "Activa o desactiva el ecualizador de 3 bandas.")
        sizer_eq.Add(self.chk_eq, 0, wx.ALL, 5)

        grid_eq = wx.FlexGridSizer(3, 3, 5, 8)
        grid_eq.AddGrowableCol(1, 1)

        self.sld_eq_low, self.lbl_eq_low = self._add_slider_row(
            box_eq, grid_eq, "Graves (dB):", -12, 12, int(round(self.effects.eq_low_db)), "dB"
        )
        self.sld_eq_mid, self.lbl_eq_mid = self._add_slider_row(
            box_eq, grid_eq, "Medios (dB):", -12, 12, int(round(self.effects.eq_mid_db)), "dB"
        )
        self.sld_eq_high, self.lbl_eq_high = self._add_slider_row(
            box_eq, grid_eq, "Agudos (dB):", -12, 12, int(round(self.effects.eq_high_db)), "dB"
        )
        sizer_eq.Add(grid_eq, 0, wx.EXPAND | wx.ALL, 5)
        main_sizer.Add(sizer_eq, 0, wx.EXPAND | wx.ALL, 8)

        # -------------------------------------------------------------
        # 2. Compresor
        # -------------------------------------------------------------
        box_comp = wx.StaticBox(panel, label="&Compresor de Voz")
        sizer_comp = wx.StaticBoxSizer(box_comp, wx.VERTICAL)

        self.chk_comp = wx.CheckBox(box_comp, label="Activar &Compresor")
        self.chk_comp.SetValue(self.effects.comp_enabled)
        setup_accessible_control(self.chk_comp, "Activar Compresor", "Nivela el volumen de la voz automáticamente.")
        sizer_comp.Add(self.chk_comp, 0, wx.ALL, 5)

        grid_comp = wx.FlexGridSizer(3, 3, 5, 8)
        grid_comp.AddGrowableCol(1, 1)

        self.sld_comp_thresh, self.lbl_comp_thresh = self._add_slider_row(
            box_comp, grid_comp, "Umbral (dB):", -40, 0, int(round(self.effects.comp_threshold_db)), "dB"
        )
        self.sld_comp_ratio, self.lbl_comp_ratio = self._add_slider_row(
            box_comp, grid_comp, "Ratio (X:1):", 1, 12, int(round(self.effects.comp_ratio)), ":1"
        )
        self.sld_comp_makeup, self.lbl_comp_makeup = self._add_slider_row(
            box_comp, grid_comp, "Ganancia (dB):", 0, 18, int(round(self.effects.comp_makeup_db)), "dB"
        )
        sizer_comp.Add(grid_comp, 0, wx.EXPAND | wx.ALL, 5)
        main_sizer.Add(sizer_comp, 0, wx.EXPAND | wx.ALL, 8)

        # -------------------------------------------------------------
        # 3. Reverb
        # -------------------------------------------------------------
        box_rev = wx.StaticBox(panel, label="&Reverb (Eco de Sala)")
        sizer_rev = wx.StaticBoxSizer(box_rev, wx.VERTICAL)

        self.chk_rev = wx.CheckBox(box_rev, label="Activar &Reverb")
        self.chk_rev.SetValue(self.effects.reverb_enabled)
        setup_accessible_control(self.chk_rev, "Activar Reverb", "Agrega reverberación a la voz del micrófono.")
        sizer_rev.Add(self.chk_rev, 0, wx.ALL, 5)

        grid_rev = wx.FlexGridSizer(2, 3, 5, 8)
        grid_rev.AddGrowableCol(1, 1)

        self.sld_rev_mix, self.lbl_rev_mix = self._add_slider_row(
            box_rev, grid_rev, "Mezcla (%):", 0, 100, int(round(self.effects.reverb_mix * 100)), "%"
        )
        self.sld_rev_decay, self.lbl_rev_decay = self._add_slider_row(
            box_rev, grid_rev, "Cola / Tamaño (%):", 5, 85, int(round(self.effects.reverb_decay * 100)), "%"
        )
        sizer_rev.Add(grid_rev, 0, wx.EXPAND | wx.ALL, 5)
        main_sizer.Add(sizer_rev, 0, wx.EXPAND | wx.ALL, 8)

        # -------------------------------------------------------------
        # 4. Delay (Eco)
        # -------------------------------------------------------------
        box_dly = wx.StaticBox(panel, label="&Delay (Eco)")
        sizer_dly = wx.StaticBoxSizer(box_dly, wx.VERTICAL)

        self.chk_dly = wx.CheckBox(box_dly, label="Activar &Delay")
        self.chk_dly.SetValue(self.effects.delay_enabled)
        setup_accessible_control(self.chk_dly, "Activar Delay", "Agrega repeticiones de eco con tiempo y retroalimentación.")
        sizer_dly.Add(self.chk_dly, 0, wx.ALL, 5)

        grid_dly = wx.FlexGridSizer(3, 3, 5, 8)
        grid_dly.AddGrowableCol(1, 1)
        self.sld_dly_time, self.lbl_dly_time = self._add_slider_row(
            box_dly, grid_dly, "Tiempo (ms):", 50, 1000, int(round(self.effects.delay_time_ms)), "ms"
        )
        self.sld_dly_fb, self.lbl_dly_fb = self._add_slider_row(
            box_dly, grid_dly, "Repeticiones (%):", 0, 85, int(round(self.effects.delay_feedback * 100)), "%"
        )
        self.sld_dly_mix, self.lbl_dly_mix = self._add_slider_row(
            box_dly, grid_dly, "Mezcla (%):", 0, 100, int(round(self.effects.delay_mix * 100)), "%"
        )
        sizer_dly.Add(grid_dly, 0, wx.EXPAND | wx.ALL, 5)
        main_sizer.Add(sizer_dly, 0, wx.EXPAND | wx.ALL, 8)

        # -------------------------------------------------------------
        # 5. Limitador (Techo de Seguridad)
        # -------------------------------------------------------------
        box_lim = wx.StaticBox(panel, label="&Limitador de Picos")
        sizer_lim = wx.StaticBoxSizer(box_lim, wx.VERTICAL)

        self.chk_lim = wx.CheckBox(box_lim, label="Activar &Limitador")
        self.chk_lim.SetValue(self.effects.limiter_enabled)
        setup_accessible_control(self.chk_lim, "Activar Limitador", "Evita saturación limitando los picos máximos de salida.")
        sizer_lim.Add(self.chk_lim, 0, wx.ALL, 5)

        grid_lim = wx.FlexGridSizer(1, 3, 5, 8)
        grid_lim.AddGrowableCol(1, 1)
        self.sld_lim_ceil, self.lbl_lim_ceil = self._add_slider_row(
            box_lim, grid_lim, "Techo (dB):", -12, 0, int(round(self.effects.limiter_ceiling_db)), "dB"
        )
        sizer_lim.Add(grid_lim, 0, wx.EXPAND | wx.ALL, 5)
        main_sizer.Add(sizer_lim, 0, wx.EXPAND | wx.ALL, 8)

        # Botones inferiores
        row_btns = wx.BoxSizer(wx.HORIZONTAL)
        btn_reset = wx.Button(panel, label="&Restablecer Valores")
        btn_close = wx.Button(panel, wx.ID_OK, label="&Cerrar y Guardar")
        btn_close.SetDefault()

        row_btns.Add(btn_reset, 0, wx.RIGHT, 10)
        row_btns.AddStretchSpacer()
        row_btns.Add(btn_close, 0)
        main_sizer.Add(row_btns, 0, wx.EXPAND | wx.ALL, 10)

        panel.SetSizer(main_sizer)

        # Eventos en tiempo real
        for chk in (self.chk_gain, self.chk_gate, self.chk_eq, self.chk_comp, self.chk_dly, self.chk_rev, self.chk_lim):
            chk.Bind(wx.EVT_CHECKBOX, self._on_change)
        for sld in (
            self.sld_gain_db,
            self.sld_gate_thresh, self.sld_gate_rel,
            self.sld_eq_low, self.sld_eq_mid, self.sld_eq_high,
            self.sld_comp_thresh, self.sld_comp_ratio, self.sld_comp_makeup,
            self.sld_dly_time, self.sld_dly_fb, self.sld_dly_mix,
            self.sld_rev_mix, self.sld_rev_decay,
            self.sld_lim_ceil,
        ):
            sld.Bind(wx.EVT_SLIDER, self._on_change)

        btn_reset.Bind(wx.EVT_BUTTON, self._on_reset)
        btn_close.Bind(wx.EVT_BUTTON, self._on_close)

    def _add_slider_row(self, parent, grid, label, min_v, max_v, val, unit):
        lbl = wx.StaticText(parent, label=label)
        sld = wx.Slider(parent, value=val, minValue=min_v, maxValue=max_v, style=wx.SL_HORIZONTAL)
        setup_accessible_control(sld, label)
        val_lbl = wx.StaticText(parent, label=f"{val}{unit}", size=(55, -1))
        grid.Add(lbl, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(sld, 1, wx.EXPAND | wx.ALIGN_CENTER_VERTICAL)
        grid.Add(val_lbl, 0, wx.ALIGN_CENTER_VERTICAL)
        return sld, val_lbl

    def _apply_and_save(self):
        cfg = {
            "gain_enabled": self.chk_gain.GetValue(),
            "gain_db": float(self.sld_gain_db.GetValue()),
            "gate_enabled": self.chk_gate.GetValue(),
            "gate_threshold_db": float(self.sld_gate_thresh.GetValue()),
            "gate_release_ms": float(self.sld_gate_rel.GetValue()),
            "eq_enabled": self.chk_eq.GetValue(),
            "eq_low_db": float(self.sld_eq_low.GetValue()),
            "eq_mid_db": float(self.sld_eq_mid.GetValue()),
            "eq_high_db": float(self.sld_eq_high.GetValue()),
            "comp_enabled": self.chk_comp.GetValue(),
            "comp_threshold_db": float(self.sld_comp_thresh.GetValue()),
            "comp_ratio": float(self.sld_comp_ratio.GetValue()),
            "comp_makeup_db": float(self.sld_comp_makeup.GetValue()),
            "delay_enabled": self.chk_dly.GetValue(),
            "delay_time_ms": float(self.sld_dly_time.GetValue()),
            "delay_feedback": self.sld_dly_fb.GetValue() / 100.0,
            "delay_mix": self.sld_dly_mix.GetValue() / 100.0,
            "reverb_enabled": self.chk_rev.GetValue(),
            "reverb_mix": self.sld_rev_mix.GetValue() / 100.0,
            "reverb_decay": self.sld_rev_decay.GetValue() / 100.0,
            "limiter_enabled": self.chk_lim.GetValue(),
            "limiter_ceiling_db": float(self.sld_lim_ceil.GetValue()),
        }
        self.effects.load_settings(cfg)
        self.config.set("mic_effects", cfg)

        self.lbl_gain_db.SetLabel(f"{self.sld_gain_db.GetValue()}dB")
        self.lbl_gate_thresh.SetLabel(f"{self.sld_gate_thresh.GetValue()}dB")
        self.lbl_gate_rel.SetLabel(f"{self.sld_gate_rel.GetValue()}ms")
        self.lbl_eq_low.SetLabel(f"{self.sld_eq_low.GetValue()}dB")
        self.lbl_eq_mid.SetLabel(f"{self.sld_eq_mid.GetValue()}dB")
        self.lbl_eq_high.SetLabel(f"{self.sld_eq_high.GetValue()}dB")
        self.lbl_comp_thresh.SetLabel(f"{self.sld_comp_thresh.GetValue()}dB")
        self.lbl_comp_ratio.SetLabel(f"{self.sld_comp_ratio.GetValue()}:1")
        self.lbl_comp_makeup.SetLabel(f"{self.sld_comp_makeup.GetValue()}dB")
        self.lbl_dly_time.SetLabel(f"{self.sld_dly_time.GetValue()}ms")
        self.lbl_dly_fb.SetLabel(f"{self.sld_dly_fb.GetValue()}%")
        self.lbl_dly_mix.SetLabel(f"{self.sld_dly_mix.GetValue()}%")
        self.lbl_rev_mix.SetLabel(f"{self.sld_rev_mix.GetValue()}%")
        self.lbl_rev_decay.SetLabel(f"{self.sld_rev_decay.GetValue()}%")
        self.lbl_lim_ceil.SetLabel(f"{self.sld_lim_ceil.GetValue()}dB")

    def _on_change(self, event):
        self._apply_and_save()

    def _on_reset(self, event):
        self.chk_gain.SetValue(False)
        self.sld_gain_db.SetValue(0)
        self.chk_gate.SetValue(False)
        self.sld_gate_thresh.SetValue(-45)
        self.sld_gate_rel.SetValue(150)
        self.chk_eq.SetValue(False)
        self.sld_eq_low.SetValue(0)
        self.sld_eq_mid.SetValue(0)
        self.sld_eq_high.SetValue(0)
        self.chk_comp.SetValue(False)
        self.sld_comp_thresh.SetValue(-18)
        self.sld_comp_ratio.SetValue(4)
        self.sld_comp_makeup.SetValue(4)
        self.chk_dly.SetValue(False)
        self.sld_dly_time.SetValue(250)
        self.sld_dly_fb.SetValue(35)
        self.sld_dly_mix.SetValue(25)
        self.chk_rev.SetValue(False)
        self.sld_rev_mix.SetValue(25)
        self.sld_rev_decay.SetValue(45)
        self.chk_lim.SetValue(False)
        self.sld_lim_ceil.SetValue(-1)
        self._apply_and_save()
        self.speaker.announce("Efectos de micrófono restablecidos")

    def _on_close(self, event):
        self._apply_and_save()
        self.EndModal(wx.ID_OK)
