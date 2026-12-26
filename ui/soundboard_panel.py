"""
Panel accesible de Botonera de Efectos (Soundboard).
Permite cargar samples de audio independientes, dispararlos en tiempo real
junto con la música y asignarles atajos de teclado personalizados.
"""

import os
import wx
from typing import Callable, Optional
from ..accessibility import get_speaker, setup_accessible_control


def format_key_event(event: wx.KeyEvent) -> Optional[str]:
    """Convierte un wx.KeyEvent en una cadena legible para wx.AcceleratorEntry (ej. 'Ctrl+1', 'F11')."""
    keycode = event.GetKeyCode()
    if keycode in (
        wx.WXK_SHIFT, wx.WXK_CONTROL, wx.WXK_ALT, wx.WXK_RAW_CONTROL,
        wx.WXK_CAPITAL, wx.WXK_NUMLOCK, wx.WXK_SCROLL, wx.WXK_TAB,
        wx.WXK_ESCAPE, wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER,
    ):
        return None

    parts = []
    if event.ControlDown():
        parts.append("Ctrl")
    if event.AltDown():
        parts.append("Alt")
    if event.ShiftDown():
        parts.append("Shift")

    # Teclas de función F1-F12
    if wx.WXK_F1 <= keycode <= wx.WXK_F12:
        key_name = f"F{keycode - wx.WXK_F1 + 1}"
    elif 32 < keycode < 127:
        key_name = chr(keycode).upper()
    elif keycode == wx.WXK_SPACE:
        key_name = "Space"
    else:
        return None

    parts.append(key_name)
    return "+".join(parts)


class ShortcutCaptureDialog(wx.Dialog):
    """Diálogo accesible para capturar una combinación de teclas."""

    def __init__(self, parent, sample_name: str, current_shortcut: str = ""):
        super().__init__(parent, title=f"Asignar Atajo - {sample_name}", size=(380, 180))
        self.shortcut: str = current_shortcut
        self.speaker = get_speaker()

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        info = wx.StaticText(
            panel,
            label="Presioná la combinación de teclas deseada (ej: Ctrl+1, Alt+A, F11).\n"
                  "Presioná Escape para cancelar o 'Quitar Atajo' para borrarlo.",
        )
        sizer.Add(info, 0, wx.ALL, 10)

        self.lbl_captured = wx.StaticText(
            panel,
            label=f"Atajo actual: {current_shortcut if current_shortcut else '(Ninguno)'}",
        )
        setup_accessible_control(self.lbl_captured, "Atajo capturado")
        sizer.Add(self.lbl_captured, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        row_btns = wx.BoxSizer(wx.HORIZONTAL)
        btn_clear = wx.Button(panel, label="&Quitar Atajo")
        btn_cancel = wx.Button(panel, wx.ID_CANCEL, label="&Cancelar")
        row_btns.Add(btn_clear, 0, wx.RIGHT, 8)
        row_btns.AddStretchSpacer()
        row_btns.Add(btn_cancel, 0)
        sizer.Add(row_btns, 0, wx.EXPAND | wx.ALL, 10)

        panel.SetSizer(sizer)
        self.CenterOnParent()

        panel.Bind(wx.EVT_KEY_DOWN, self._on_key_down)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_key_down)
        btn_clear.Bind(wx.EVT_BUTTON, self._on_clear)

    def _on_key_down(self, event: wx.KeyEvent):
        if event.GetKeyCode() == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_CANCEL)
            return

        formatted = format_key_event(event)
        if formatted:
            self.shortcut = formatted
            self.speaker.announce(f"Atajo asignado: {formatted}", interrupt=True)
            self.EndModal(wx.ID_OK)
        else:
            event.Skip()

    def _on_clear(self, event):
        self.shortcut = ""
        self.speaker.announce("Atajo eliminado", interrupt=True)
        self.EndModal(wx.ID_OK)


class SoundboardPanel(wx.Panel):
    """Panel de botonera de efectos con lista independiente y atajos configurables."""

    def __init__(
        self,
        parent,
        engine,
        config,
        on_shortcuts_changed: Optional[Callable[[], None]] = None,
        board_attr: str = "soundboard",
    ):
        super().__init__(parent)
        self.engine = engine
        self.config = config
        self.board = getattr(engine, board_attr)
        self.speaker = get_speaker()
        self.on_shortcuts_changed = on_shortcuts_changed

        self._build_ui()
        self.refresh_list()

    def _build_ui(self):
        sizer = wx.BoxSizer(wx.VERTICAL)

        self.list_ctrl = wx.ListCtrl(self, style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.BORDER_SUNKEN)
        self.list_ctrl.InsertColumn(0, "Efecto / Sample", width=220)
        self.list_ctrl.InsertColumn(1, "Atajo de Teclado", width=130)
        self.list_ctrl.InsertColumn(2, "Archivo", width=260)
        setup_accessible_control(
            self.list_ctrl,
            "Lista de efectos de botonera",
            "Lista independiente de samples. Presioná Enter o el botón Reproducir para disparar.",
        )
        sizer.Add(self.list_ctrl, 1, wx.EXPAND | wx.ALL, 5)

        row_btns = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_play = wx.Button(self, label="&Reproducir")
        self.btn_stop_all = wx.Button(self, label="&Detener Todos")
        self.btn_add = wx.Button(self, label="&Agregar Sample...")
        self.btn_shortcut = wx.Button(self, label="Asignar A&tajo...")
        self.btn_remove = wx.Button(self, label="&Quitar")

        setup_accessible_control(self.btn_play, "Reproducir efecto", "Dispara el efecto seleccionado.")
        setup_accessible_control(self.btn_stop_all, "Detener todos los efectos", "Detiene todos los efectos activos.")
        setup_accessible_control(self.btn_add, "Agregar sample", "Agrega un archivo de audio a la botonera.")
        setup_accessible_control(self.btn_shortcut, "Asignar atajo", "Asigna una tecla o combinación al efecto.")
        setup_accessible_control(self.btn_remove, "Quitar sample", "Elimina el efecto seleccionado de la botonera.")

        row_btns.Add(self.btn_play, 0, wx.RIGHT, 6)
        row_btns.Add(self.btn_stop_all, 0, wx.RIGHT, 12)
        row_btns.Add(self.btn_add, 0, wx.RIGHT, 6)
        row_btns.Add(self.btn_shortcut, 0, wx.RIGHT, 6)
        row_btns.Add(self.btn_remove, 0, wx.RIGHT, 12)

        lbl_vol = wx.StaticText(self, label="Volumen:")
        init_vol = int(self.config.get("soundboard_volume", 90))
        self.slider_vol = wx.Slider(self, value=init_vol, minValue=0, maxValue=100, size=(110, -1), style=wx.SL_HORIZONTAL)
        setup_accessible_control(self.slider_vol, "Volumen de botonera", "Ajusta el volumen de los efectos de la botonera.")
        self.lbl_vol_val = wx.StaticText(self, label=f"{init_vol}%", size=(38, -1))

        row_btns.Add(lbl_vol, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        row_btns.Add(self.slider_vol, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        row_btns.Add(self.lbl_vol_val, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer.Add(row_btns, 0, wx.EXPAND | wx.ALL, 5)

        self.SetSizer(sizer)

        self.btn_play.Bind(wx.EVT_BUTTON, self.OnPlay)
        self.btn_stop_all.Bind(wx.EVT_BUTTON, self.OnStopAll)
        self.btn_add.Bind(wx.EVT_BUTTON, self.OnAdd)
        self.btn_shortcut.Bind(wx.EVT_BUTTON, self.OnAssignShortcut)
        self.btn_remove.Bind(wx.EVT_BUTTON, self.OnRemove)
        self.slider_vol.Bind(wx.EVT_SLIDER, self.OnVolumeChange)
        self.list_ctrl.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.OnPlay)

    def OnVolumeChange(self, event):
        val = self.slider_vol.GetValue()
        self.engine.set_soundboard_volume(val)
        self.lbl_vol_val.SetLabel(f"{val}%")

    def refresh_volume(self):
        val = int(self.config.get("soundboard_volume", 90))
        self.slider_vol.SetValue(val)
        self.lbl_vol_val.SetLabel(f"{val}%")

    def refresh_list(self):
        self.list_ctrl.DeleteAllItems()
        for idx, item in enumerate(self.board.samples):
            name = item.get("name", "Sin nombre")
            shortcut = item.get("shortcut", "") or "(Sin atajo)"
            path = item.get("path", "")
            row = self.list_ctrl.InsertItem(idx, name)
            self.list_ctrl.SetItem(row, 1, shortcut)
            self.list_ctrl.SetItem(row, 2, os.path.basename(path))

    def _get_selected_index(self) -> int:
        return self.list_ctrl.GetFirstSelected()

    def OnPlay(self, event):
        idx = self._get_selected_index()
        if idx < 0:
            self.speaker.announce("Seleccioná un efecto de la lista primero.", interrupt=True)
            return
        if not self.board.play_sample(idx):
            self.speaker.announce("No se pudo reproducir el efecto.", sound_cue="error", interrupt=True)

    def OnStopAll(self, event):
        self.board.stop_all()
        self.speaker.announce("Efectos detenidos", interrupt=True)

    def OnAdd(self, event):
        wildcard = "Archivos de audio (*.wav;*.mp3;*.ogg;*.flac)|*.wav;*.mp3;*.ogg;*.flac|Todos (*.*)|*.*"
        with wx.FileDialog(
            self,
            "Seleccionar audio para botonera",
            wildcard=wildcard,
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST | wx.FD_MULTIPLE,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                paths = dlg.GetPaths()
                for p in paths:
                    name = os.path.splitext(os.path.basename(p))[0]
                    self.board.add_sample(name, p, "")
                self.refresh_list()
                self.speaker.announce(f"Se agregaron {len(paths)} efectos a la botonera")

    def OnAssignShortcut(self, event):
        idx = self._get_selected_index()
        if idx < 0:
            self.speaker.announce("Seleccioná un efecto para asignarle un atajo.", interrupt=True)
            return
        sample = self.board.samples[idx]
        with ShortcutCaptureDialog(self, sample.get("name", ""), sample.get("shortcut", "")) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                self.board.set_shortcut(idx, dlg.shortcut)
                self.refresh_list()
                if self.on_shortcuts_changed:
                    self.on_shortcuts_changed()

    def OnRemove(self, event):
        idx = self._get_selected_index()
        if idx < 0:
            return
        self.board.remove_sample(idx)
        self.refresh_list()
        if self.on_shortcuts_changed:
            self.on_shortcuts_changed()
        self.speaker.announce("Efecto eliminado de la botonera")
