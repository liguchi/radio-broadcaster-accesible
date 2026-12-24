"""
Diálogo accesible del Gestor de Eventos Programados para Radio Broadcaster Accesible.
"""

import os
import wx
from typing import Any, Dict, List, Optional

from ..accessibility import AccessibleSpeaker, setup_accessible_control
from ..event_manager import ACTION_LABELS, DAY_NAMES, EventManager


class EventEditorDialog(wx.Dialog):
    """Subdiálogo accesible para crear o editar un evento programado."""

    def __init__(self, parent, event_data: Optional[Dict[str, Any]] = None):
        title = "Editar Evento" if event_data else "Nuevo Evento Programado"
        super().__init__(parent, title=title, size=(480, 420), style=wx.DEFAULT_DIALOG_STYLE)
        self.event_data = dict(event_data) if event_data else {}
        self.action_keys = list(ACTION_LABELS.keys())
        self._build_ui()
        self.CenterOnParent()

    def _build_ui(self) -> None:
        panel = wx.Panel(self)
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Nombre
        row_name = wx.BoxSizer(wx.HORIZONTAL)
        lbl_name = wx.StaticText(panel, label="&Nombre:")
        self.txt_name = wx.TextCtrl(panel, value=self.event_data.get("name", ""))
        setup_accessible_control(self.txt_name, "Nombre del evento")
        row_name.Add(lbl_name, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        row_name.Add(self.txt_name, 1)
        main_sizer.Add(row_name, 0, wx.EXPAND | wx.ALL, 8)

        # Hora (HH:MM)
        row_time = wx.BoxSizer(wx.HORIZONTAL)
        lbl_time = wx.StaticText(panel, label="&Hora (HH:MM):")
        saved_time = self.event_data.get("time", "08:00")
        try:
            hh, mm = [int(x) for x in saved_time.split(":")]
        except Exception:
            hh, mm = 8, 0
        self.spin_hour = wx.SpinCtrl(panel, min=0, max=23, initial=hh, size=(65, -1))
        self.spin_min = wx.SpinCtrl(panel, min=0, max=59, initial=mm, size=(65, -1))
        setup_accessible_control(self.spin_hour, "Hora del evento (0 a 23)")
        setup_accessible_control(self.spin_min, "Minutos del evento (0 a 59)")
        row_time.Add(lbl_time, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        row_time.Add(self.spin_hour, 0, wx.RIGHT, 4)
        row_time.Add(wx.StaticText(panel, label=":"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        row_time.Add(self.spin_min, 0)
        main_sizer.Add(row_time, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Días de la semana
        box_days = wx.StaticBox(panel, label="&Días de la semana (vacío = todos los días)")
        sizer_days = wx.StaticBoxSizer(box_days, wx.HORIZONTAL)
        saved_days = set(self.event_data.get("days", []))
        self.chk_days: List[wx.CheckBox] = []
        for idx, dname in enumerate(DAY_NAMES):
            chk = wx.CheckBox(box_days, label=dname)
            chk.SetValue(idx in saved_days)
            setup_accessible_control(chk, f"Día {dname}")
            sizer_days.Add(chk, 0, wx.RIGHT, 6)
            self.chk_days.append(chk)
        main_sizer.Add(sizer_days, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Acción
        row_action = wx.BoxSizer(wx.HORIZONTAL)
        lbl_action = wx.StaticText(panel, label="&Acción:")
        self.cb_action = wx.Choice(panel, choices=[ACTION_LABELS[k] for k in self.action_keys])
        saved_action = self.event_data.get("action", "play_tanda")
        act_idx = self.action_keys.index(saved_action) if saved_action in self.action_keys else 0
        self.cb_action.SetSelection(act_idx)
        setup_accessible_control(self.cb_action, "Acción a ejecutar")
        row_action.Add(lbl_action, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        row_action.Add(self.cb_action, 1)
        main_sizer.Add(row_action, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Archivo de audio (para play_tanda)
        row_file = wx.BoxSizer(wx.HORIZONTAL)
        lbl_file = wx.StaticText(panel, label="Ar&chivo:")
        self.txt_target = wx.TextCtrl(panel, value=self.event_data.get("target", ""))
        self.btn_browse = wx.Button(panel, label="E&xaminar...")
        setup_accessible_control(self.txt_target, "Ruta del archivo de audio")
        setup_accessible_control(self.btn_browse, "Examinar archivo de audio")
        row_file.Add(lbl_file, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        row_file.Add(self.txt_target, 1, wx.RIGHT, 6)
        row_file.Add(self.btn_browse, 0)
        main_sizer.Add(row_file, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Habilitado
        self.chk_enabled = wx.CheckBox(panel, label="Evento &habilitado")
        self.chk_enabled.SetValue(bool(self.event_data.get("enabled", True)))
        setup_accessible_control(self.chk_enabled, "Evento habilitado")
        main_sizer.Add(self.chk_enabled, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Botones Aceptar / Cancelar
        btns = self.CreateButtonSizer(wx.OK | wx.CANCEL)
        if btns:
            main_sizer.Add(btns, 0, wx.ALIGN_RIGHT | wx.ALL, 8)

        panel.SetSizer(main_sizer)

        self.cb_action.Bind(wx.EVT_CHOICE, self._on_action_change)
        self.btn_browse.Bind(wx.EVT_BUTTON, self._on_browse)
        self._on_action_change()

    def _on_action_change(self, event=None) -> None:
        idx = self.cb_action.GetSelection()
        is_tanda = (0 <= idx < len(self.action_keys) and self.action_keys[idx] == "play_tanda")
        self.txt_target.Enable(is_tanda)
        self.btn_browse.Enable(is_tanda)

    def _on_browse(self, event=None) -> None:
        dlg = wx.FileDialog(
            self,
            "Seleccionar archivo de audio para el evento",
            wildcard="Archivos de audio (*.mp3;*.wav;*.ogg;*.flac)|*.mp3;*.wav;*.ogg;*.flac|Todos (*.*)|*.*",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        if dlg.ShowModal() == wx.ID_OK:
            self.txt_target.SetValue(dlg.GetPath())
        dlg.Destroy()

    def get_result(self) -> Dict[str, Any]:
        idx = self.cb_action.GetSelection()
        action = self.action_keys[idx] if 0 <= idx < len(self.action_keys) else "play_tanda"
        days = [i for i, chk in enumerate(self.chk_days) if chk.GetValue()]
        time_str = f"{self.spin_hour.GetValue():02d}:{self.spin_min.GetValue():02d}"
        name = self.txt_name.GetValue().strip() or ACTION_LABELS.get(action, "Evento")
        return {
            "name": name,
            "time": time_str,
            "days": days,
            "action": action,
            "target": self.txt_target.GetValue().strip() if action == "play_tanda" else "",
            "enabled": self.chk_enabled.GetValue(),
        }


class EventsDialog(wx.Dialog):
    """Ventana principal del Gestor de Eventos Programados."""

    def __init__(self, parent, event_manager: EventManager, config):
        super().__init__(
            parent,
            title="Gestor de Eventos Programados",
            size=(620, 440),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.event_manager = event_manager
        self.config = config
        self.speaker = AccessibleSpeaker(config)
        self._build_ui()
        self._refresh_list()
        self.CenterOnParent()

    def _build_ui(self) -> None:
        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        lbl = wx.StaticText(panel, label="Eventos programados (se ejecutan automáticamente según la hora):")
        sizer.Add(lbl, 0, wx.ALL, 8)

        self.listbox = wx.ListBox(panel, style=wx.LB_SINGLE | wx.LB_NEEDED_SB)
        setup_accessible_control(
            self.listbox,
            "Lista de eventos programados",
            "Usa flechas arriba y abajo para seleccionar un evento.",
        )
        sizer.Add(self.listbox, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        row_btns = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_add = wx.Button(panel, label="&Agregar...")
        self.btn_edit = wx.Button(panel, label="&Editar...")
        self.btn_toggle = wx.Button(panel, label="Ac&tivar / Desactivar")
        self.btn_remove = wx.Button(panel, label="E&liminar")
        self.btn_close = wx.Button(panel, wx.ID_CLOSE, label="&Cerrar")

        setup_accessible_control(self.btn_add, "Agregar nuevo evento")
        setup_accessible_control(self.btn_edit, "Editar evento seleccionado")
        setup_accessible_control(self.btn_toggle, "Activar o desactivar evento seleccionado")
        setup_accessible_control(self.btn_remove, "Eliminar evento seleccionado")

        row_btns.Add(self.btn_add, 0, wx.RIGHT, 6)
        row_btns.Add(self.btn_edit, 0, wx.RIGHT, 6)
        row_btns.Add(self.btn_toggle, 0, wx.RIGHT, 6)
        row_btns.Add(self.btn_remove, 0, wx.RIGHT, 6)
        row_btns.AddStretchSpacer()
        row_btns.Add(self.btn_close, 0)
        sizer.Add(row_btns, 0, wx.EXPAND | wx.ALL, 8)

        panel.SetSizer(sizer)

        self.btn_add.Bind(wx.EVT_BUTTON, self._on_add)
        self.btn_edit.Bind(wx.EVT_BUTTON, self._on_edit)
        self.btn_toggle.Bind(wx.EVT_BUTTON, self._on_toggle)
        self.btn_remove.Bind(wx.EVT_BUTTON, self._on_remove)
        self.btn_close.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_OK))
        self.listbox.Bind(wx.EVT_LISTBOX_DCLICK, self._on_edit)

    def _format_event(self, ev: Dict[str, Any]) -> str:
        estado = "Activado" if ev.get("enabled", True) else "Desactivado"
        days = ev.get("days", [])
        days_str = "Todos" if not days else ",".join(DAY_NAMES[d] for d in days if 0 <= d < 7)
        action_label = ACTION_LABELS.get(ev.get("action", ""), ev.get("action", ""))
        target = ev.get("target", "")
        extra = f" ({os.path.basename(target)})" if target else ""
        return f"[{estado}] {ev.get('time', '00:00')} ({days_str}) - {ev.get('name', '')}: {action_label}{extra}"

    def _refresh_list(self, select_idx: int = -1) -> None:
        self.listbox.Clear()
        events = self.event_manager.get_events()
        for ev in events:
            self.listbox.Append(self._format_event(ev))
        if events:
            idx = select_idx if 0 <= select_idx < len(events) else 0
            self.listbox.SetSelection(idx)

    def _on_add(self, event=None) -> None:
        with EventEditorDialog(self) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                data = dlg.get_result()
                self.event_manager.add_event(**data)
                self._refresh_list(self.listbox.GetCount())
                self.speaker.announce(f"Evento agregado: {data['name']}")

    def _on_edit(self, event=None) -> None:
        idx = self.listbox.GetSelection()
        events = self.event_manager.get_events()
        if not (0 <= idx < len(events)):
            return
        with EventEditorDialog(self, events[idx]) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                data = dlg.get_result()
                self.event_manager.update_event(idx, data)
                self._refresh_list(idx)
                self.speaker.announce(f"Evento actualizado: {data['name']}")

    def _on_toggle(self, event=None) -> None:
        idx = self.listbox.GetSelection()
        new_state = self.event_manager.toggle_event(idx)
        if new_state is not None:
            self._refresh_list(idx)
            estado = "activado" if new_state else "desactivado"
            self.speaker.announce(f"Evento {estado}")

    def _on_remove(self, event=None) -> None:
        idx = self.listbox.GetSelection()
        if self.event_manager.remove_event(idx):
            self._refresh_list(max(0, idx - 1))
            self.speaker.announce("Evento eliminado")
