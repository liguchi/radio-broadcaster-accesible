"""
Diálogo accesible de configuración de efectos de micrófono en tiempo real:
Ecualizador de 3 bandas, Compresor y Reverb.
"""

import wx
from ..accessibility import get_speaker, setup_accessible_control


class MicEffectsDialog(wx.Dialog):
    """Diálogo para ajustar efectos del micrófono en tiempo real."""

    def __init__(self, parent, engine, config):
        super().__init__(parent, title="Efectos de Micrófono (Tiempo Real)", size=(480, 560))
        self.engine = engine
        self.config = config
        self.speaker = get_speaker()
        self.effects = self.engine.mic_effects

        self._build_ui()
        self.CenterOnParent()

    def _build_ui(self):
        panel = wx.Panel(self)
        main_sizer = wx.BoxSizer(wx.VERTICAL)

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
        for chk in (self.chk_eq, self.chk_comp, self.chk_rev):
            chk.Bind(wx.EVT_CHECKBOX, self._on_change)
        for sld in (
            self.sld_eq_low, self.sld_eq_mid, self.sld_eq_high,
            self.sld_comp_thresh, self.sld_comp_ratio, self.sld_comp_makeup,
            self.sld_rev_mix, self.sld_rev_decay,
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
            "eq_enabled": self.chk_eq.GetValue(),
            "eq_low_db": float(self.sld_eq_low.GetValue()),
            "eq_mid_db": float(self.sld_eq_mid.GetValue()),
            "eq_high_db": float(self.sld_eq_high.GetValue()),
            "comp_enabled": self.chk_comp.GetValue(),
            "comp_threshold_db": float(self.sld_comp_thresh.GetValue()),
            "comp_ratio": float(self.sld_comp_ratio.GetValue()),
            "comp_makeup_db": float(self.sld_comp_makeup.GetValue()),
            "reverb_enabled": self.chk_rev.GetValue(),
            "reverb_mix": self.sld_rev_mix.GetValue() / 100.0,
            "reverb_decay": self.sld_rev_decay.GetValue() / 100.0,
        }
        self.effects.load_settings(cfg)
        self.config.set("mic_effects", cfg)

        self.lbl_eq_low.SetLabel(f"{self.sld_eq_low.GetValue()}dB")
        self.lbl_eq_mid.SetLabel(f"{self.sld_eq_mid.GetValue()}dB")
        self.lbl_eq_high.SetLabel(f"{self.sld_eq_high.GetValue()}dB")
        self.lbl_comp_thresh.SetLabel(f"{self.sld_comp_thresh.GetValue()}dB")
        self.lbl_comp_ratio.SetLabel(f"{self.sld_comp_ratio.GetValue()}:1")
        self.lbl_comp_makeup.SetLabel(f"{self.sld_comp_makeup.GetValue()}dB")
        self.lbl_rev_mix.SetLabel(f"{self.sld_rev_mix.GetValue()}%")
        self.lbl_rev_decay.SetLabel(f"{self.sld_rev_decay.GetValue()}%")

    def _on_change(self, event):
        self._apply_and_save()

    def _on_reset(self, event):
        self.chk_eq.SetValue(False)
        self.sld_eq_low.SetValue(0)
        self.sld_eq_mid.SetValue(0)
        self.sld_eq_high.SetValue(0)
        self.chk_comp.SetValue(False)
        self.sld_comp_thresh.SetValue(-18)
        self.sld_comp_ratio.SetValue(4)
        self.sld_comp_makeup.SetValue(4)
        self.chk_rev.SetValue(False)
        self.sld_rev_mix.SetValue(25)
        self.sld_rev_decay.SetValue(45)
        self._apply_and_save()
        self.speaker.announce("Efectos de micrófono restablecidos")

    def _on_close(self, event):
        self._apply_and_save()
        self.EndModal(wx.ID_OK)
