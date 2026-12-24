"""
Panel reutilizable de gestión y reproducción de listas (Música / Tandas).
Incluye controles independientes, accesibilidad completa y guardado/carga de playlists M3U.
"""

import os
from typing import List, Callable

import wx

from ..accessibility import setup_accessible_control, announce_speech, play_cue


AUDIO_WILDCARD = (
    "Archivos de audio (*.mp3;*.wav;*.flac;*.ogg;*.aac;*.m4a)|"
    "*.mp3;*.wav;*.flac;*.ogg;*.aac;*.m4a|Todos los archivos (*.*)|*.*"
)
PLAYLIST_WILDCARD = "Playlists M3U (*.m3u;*.m3u8)|*.m3u;*.m3u8"


class PlaylistPanel(wx.Panel):
    """Panel independiente para gestionar y reproducir una lista de audio."""

    def __init__(
        self,
        parent: wx.Window,
        title: str,
        label_name: str,
        player,
        config,
        config_playlist_key: str,
        config_mode_key: str,
        speech_enabled_fn: Callable[[], bool],
    ):
        super().__init__(parent)
        self.label_name = label_name
        self.player = player
        self.config = config
        self.config_playlist_key = config_playlist_key
        self.config_mode_key = config_mode_key
        self.speech_enabled_fn = speech_enabled_fn
        self.playlist_paths: List[str] = []

        box = wx.StaticBox(self, label=title)
        sizer = wx.StaticBoxSizer(box, wx.VERTICAL)

        # Fila 1: Controles de reproducción
        row_ctrl = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_add = wx.Button(box, label="&Añadir...")
        self.btn_play_pause = wx.Button(box, label="&Reproducir / Pausar")
        self.btn_stop = wx.Button(box, label="&Detener")
        self.btn_prev = wx.Button(box, label="A&nterior")
        self.btn_next = wx.Button(box, label="S&iguiente")
        self.btn_remove = wx.Button(box, label="&Quitar")

        setup_accessible_control(self.btn_add, f"Añadir archivos a {label_name}")
        setup_accessible_control(self.btn_play_pause, f"Reproducir o pausar {label_name}")
        setup_accessible_control(self.btn_stop, f"Detener {label_name}")
        setup_accessible_control(self.btn_prev, f"Pista anterior de {label_name}")
        setup_accessible_control(self.btn_next, f"Siguiente pista de {label_name}")
        setup_accessible_control(self.btn_remove, f"Quitar pista seleccionada de {label_name}")

        for btn in (
            self.btn_add,
            self.btn_play_pause,
            self.btn_stop,
            self.btn_prev,
            self.btn_next,
            self.btn_remove,
        ):
            row_ctrl.Add(btn, 0, wx.RIGHT, 4)

        sizer.Add(row_ctrl, 0, wx.ALL, 5)

        # Fila 2: Gestión de playlists (Nueva/Limpiar, Cargar, Guardar)
        row_pl = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_clear = wx.Button(box, label="Nueva / Limpiar")
        self.btn_load_pl = wx.Button(box, label="Cargar Playlist...")
        self.btn_save_pl = wx.Button(box, label="Guardar Playlist...")

        setup_accessible_control(self.btn_clear, f"Nueva o limpiar lista de {label_name}")
        setup_accessible_control(self.btn_load_pl, f"Cargar playlist en {label_name}")
        setup_accessible_control(self.btn_save_pl, f"Guardar playlist de {label_name}")

        row_pl.Add(self.btn_clear, 0, wx.RIGHT, 4)
        row_pl.Add(self.btn_load_pl, 0, wx.RIGHT, 4)
        row_pl.Add(self.btn_save_pl, 0)
        sizer.Add(row_pl, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 5)

        # Fila 3: Modo de reproducción
        row_mode = wx.BoxSizer(wx.HORIZONTAL)
        lbl_mode = wx.StaticText(box, label="Modo:")
        self.cb_mode = wx.Choice(
            box,
            choices=[
                "Repetir toda la lista",
                "Repetir pista actual",
                "Reproducción aleatoria",
                "Detener al terminar pista",
            ],
        )
        self.mode_keys = ["loop_all", "repeat_one", "shuffle", "stop_after"]
        saved_mode = self.config.get(self.config_mode_key, "loop_all")
        mode_idx = self.mode_keys.index(saved_mode) if saved_mode in self.mode_keys else 0
        self.cb_mode.SetSelection(mode_idx)
        self.player.playback_mode = self.mode_keys[mode_idx]
        setup_accessible_control(
            self.cb_mode,
            f"Modo de reproducción de {label_name}",
            f"Elige cómo avanza la lista de {label_name} al finalizar cada pista.",
        )

        row_mode.Add(lbl_mode, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        row_mode.Add(self.cb_mode, 0)
        sizer.Add(row_mode, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 5)

        # Fila 4: Fade In / Fade Out (solo para reproductor de música)
        if self.config_playlist_key == "playlist":
            row_fade = wx.BoxSizer(wx.HORIZONTAL)
            self.chk_fade = wx.CheckBox(box, label="Fade In / Out")
            fade_enabled = bool(self.config.get("fade_enabled", True))
            self.chk_fade.SetValue(fade_enabled)
            setup_accessible_control(
                self.chk_fade,
                "Activar Fade In y Fade Out",
                "Suaviza el inicio y el final de las pistas para evitar silencios al transmitir.",
            )

            lbl_fi = wx.StaticText(box, label="In (ms):")
            self.spin_fade_in = wx.SpinCtrl(
                box,
                min=0,
                max=10000,
                initial=int(self.config.get("fade_in_ms", 1500)),
                size=(75, -1),
            )
            setup_accessible_control(self.spin_fade_in, "Duración de Fade In en milisegundos")

            lbl_fo = wx.StaticText(box, label="Out (ms):")
            self.spin_fade_out = wx.SpinCtrl(
                box,
                min=0,
                max=10000,
                initial=int(self.config.get("fade_out_ms", 2000)),
                size=(75, -1),
            )
            setup_accessible_control(self.spin_fade_out, "Duración de Fade Out en milisegundos")

            self.spin_fade_in.Enable(fade_enabled)
            self.spin_fade_out.Enable(fade_enabled)

            row_fade.Add(self.chk_fade, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
            row_fade.Add(lbl_fi, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
            row_fade.Add(self.spin_fade_in, 0, wx.RIGHT, 10)
            row_fade.Add(lbl_fo, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
            row_fade.Add(self.spin_fade_out, 0)
            sizer.Add(row_fade, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 5)

            self.chk_fade.Bind(wx.EVT_CHECKBOX, self.OnFadeChanged)
            self.spin_fade_in.Bind(wx.EVT_SPINCTRL, self.OnFadeChanged)
            self.spin_fade_out.Bind(wx.EVT_SPINCTRL, self.OnFadeChanged)

        # Lista de pistas
        self.listbox = wx.ListBox(box, style=wx.LB_SINGLE | wx.LB_NEEDED_SB)
        setup_accessible_control(
            self.listbox,
            f"Lista de {label_name}",
            "Usa flechas arriba y abajo para seleccionar una pista. Pulsa Enter para reproducirla o Supr para eliminarla.",
        )
        sizer.Add(self.listbox, 1, wx.EXPAND | wx.ALL, 5)

        # Información de pista actual
        self.lbl_track_info = wx.StaticText(box, label="Pista: Ninguna cargada | 00:00 / 00:00")
        setup_accessible_control(
            self.lbl_track_info,
            f"Información de tiempo y título de {label_name}",
        )
        sizer.Add(self.lbl_track_info, 0, wx.ALL, 5)

        self.SetSizer(sizer)

        # Eventos
        self.btn_add.Bind(wx.EVT_BUTTON, self.OnAddFiles)
        self.btn_play_pause.Bind(wx.EVT_BUTTON, self.OnPlayPause)
        self.btn_stop.Bind(wx.EVT_BUTTON, self.OnStop)
        self.btn_prev.Bind(wx.EVT_BUTTON, self.OnPrev)
        self.btn_next.Bind(wx.EVT_BUTTON, self.OnNext)
        self.btn_remove.Bind(wx.EVT_BUTTON, self.OnRemoveFile)
        self.btn_clear.Bind(wx.EVT_BUTTON, self.OnClearList)
        self.btn_load_pl.Bind(wx.EVT_BUTTON, self.OnLoadPlaylist)
        self.btn_save_pl.Bind(wx.EVT_BUTTON, self.OnSavePlaylist)
        self.cb_mode.Bind(wx.EVT_CHOICE, self.OnModeChoice)
        self.listbox.Bind(wx.EVT_LISTBOX_DCLICK, self.OnListboxActivate)
        self.listbox.Bind(wx.EVT_KEY_DOWN, self.OnListboxKeyDown)

    def _speak(self, text: str) -> None:
        announce_speech(text, enabled=self.speech_enabled_fn())

    def load_saved_playlist(self) -> None:
        """Carga la lista guardada en la configuración al iniciar."""
        saved_tracks = self.config.get(self.config_playlist_key, [])
        valid_tracks = [t for t in saved_tracks if isinstance(t, str) and os.path.exists(t)]
        self.playlist_paths = valid_tracks
        self.listbox.Clear()
        for path in valid_tracks:
            self.listbox.Append(os.path.basename(path))
        self.player.set_playlist(valid_tracks)
        if valid_tracks:
            self.listbox.SetSelection(0)

    def OnAddFiles(self, event=None) -> None:
        last_dir = self.config.get("last_folder", "")
        dlg = wx.FileDialog(
            self,
            message=f"Seleccionar archivos de audio para {self.label_name}",
            defaultDir=last_dir if os.path.isdir(last_dir) else "",
            wildcard=AUDIO_WILDCARD,
            style=wx.FD_OPEN | wx.FD_MULTIPLE | wx.FD_FILE_MUST_EXIST,
        )
        if dlg.ShowModal() == wx.ID_OK:
            paths = dlg.GetPaths()
            if paths:
                self.config.set("last_folder", os.path.dirname(paths[0]))
                for p in paths:
                    self.playlist_paths.append(p)
                    self.listbox.Append(os.path.basename(p))
                self.player.set_playlist(self.playlist_paths)
                self.config.set(self.config_playlist_key, self.playlist_paths)
                self._speak(f"{len(paths)} archivos añadidos a {self.label_name}.")
        dlg.Destroy()

    def OnPlayPause(self, event=None) -> None:
        if self.player.is_playing and not self.player.is_paused:
            self.player.pause()
            play_cue("click")
            self._speak(f"{self.label_name.capitalize()} en pausa.")
        elif self.player.is_paused:
            self.player.pause()
            play_cue("click")
            self._speak(f"Reanudando {self.label_name}.")
        else:
            sel = self.listbox.GetSelection()
            idx = sel if sel != wx.NOT_FOUND else 0
            if self.player.play(idx):
                self.listbox.SetSelection(idx)
                play_cue("click")
                self._speak(f"Reproduciendo {self.label_name}: {os.path.basename(self.playlist_paths[idx])}")
            else:
                self._speak(f"No hay archivos en {self.label_name}.")

    def OnStop(self, event=None) -> None:
        self.player.stop()
        play_cue("click")
        self.lbl_track_info.SetLabel("Pista: Detenida | 00:00 / 00:00")
        self._speak(f"{self.label_name.capitalize()} detenida.")

    def OnNext(self, event=None) -> None:
        if self.player.next_track():
            idx = self.player.current_index
            self.listbox.SetSelection(idx)
            play_cue("click")
            self._speak(f"Siguiente en {self.label_name}: {os.path.basename(self.playlist_paths[idx])}")
        else:
            self._speak(f"No hay siguiente pista en {self.label_name}.")

    def OnPrev(self, event=None) -> None:
        if self.player.prev_track():
            idx = self.player.current_index
            self.listbox.SetSelection(idx)
            play_cue("click")
            self._speak(f"Anterior en {self.label_name}: {os.path.basename(self.playlist_paths[idx])}")
        else:
            self._speak(f"No hay pista anterior en {self.label_name}.")

    def OnRemoveFile(self, event=None) -> None:
        sel = self.listbox.GetSelection()
        if sel != wx.NOT_FOUND and 0 <= sel < len(self.playlist_paths):
            removed_name = os.path.basename(self.playlist_paths[sel])
            del self.playlist_paths[sel]
            self.listbox.Delete(sel)
            self.player.remove_track(sel)
            self.config.set(self.config_playlist_key, self.playlist_paths)
            if self.playlist_paths:
                new_sel = min(sel, len(self.playlist_paths) - 1)
                self.listbox.SetSelection(new_sel)
            self._speak(f"Eliminada de {self.label_name}: {removed_name}")

    def OnClearList(self, event=None) -> None:
        self.player.stop()
        self.playlist_paths.clear()
        self.listbox.Clear()
        self.player.set_playlist([])
        self.config.set(self.config_playlist_key, [])
        self.lbl_track_info.SetLabel("Pista: Ninguna cargada | 00:00 / 00:00")
        self._speak(f"Lista de {self.label_name} vaciada.")

    def OnSavePlaylist(self, event=None) -> None:
        if not self.playlist_paths:
            self._speak(f"La lista de {self.label_name} está vacía, no hay nada para guardar.")
            return

        last_pl_dir = self.config.get("last_playlist_folder", "")
        dlg = wx.FileDialog(
            self,
            message=f"Guardar playlist de {self.label_name}",
            defaultDir=last_pl_dir if os.path.isdir(last_pl_dir) else "",
            defaultFile=f"playlist_{self.label_name}.m3u",
            wildcard=PLAYLIST_WILDCARD,
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        )
        if dlg.ShowModal() == wx.ID_OK:
            save_path = dlg.GetPath()
            try:
                self.config.set("last_playlist_folder", os.path.dirname(save_path))
                with open(save_path, "w", encoding="utf-8") as f:
                    f.write("#EXTM3U\n")
                    for track in self.playlist_paths:
                        f.write(track + "\n")
                self._speak(f"Playlist de {self.label_name} guardada con {len(self.playlist_paths)} pistas.")
            except Exception as e:
                wx.MessageBox(f"No se pudo guardar la playlist:\n{e}", "Error", wx.OK | wx.ICON_ERROR)
        dlg.Destroy()

    def OnLoadPlaylist(self, event=None) -> None:
        last_pl_dir = self.config.get("last_playlist_folder", "")
        dlg = wx.FileDialog(
            self,
            message=f"Cargar playlist en {self.label_name}",
            defaultDir=last_pl_dir if os.path.isdir(last_pl_dir) else "",
            wildcard=PLAYLIST_WILDCARD,
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        if dlg.ShowModal() == wx.ID_OK:
            pl_path = dlg.GetPath()
            pl_dir = os.path.dirname(pl_path)
            self.config.set("last_playlist_folder", pl_dir)
            loaded_tracks: List[str] = []
            try:
                with open(pl_path, "r", encoding="utf-8", errors="replace") as f:
                    for raw_line in f:
                        line = raw_line.strip()
                        if not line or line.startswith("#"):
                            continue
                        candidate = line if os.path.isabs(line) else os.path.join(pl_dir, line)
                        if os.path.exists(candidate):
                            loaded_tracks.append(candidate)

                self.player.stop()
                self.playlist_paths = loaded_tracks
                self.listbox.Clear()
                for track in loaded_tracks:
                    self.listbox.Append(os.path.basename(track))
                self.player.set_playlist(loaded_tracks)
                self.config.set(self.config_playlist_key, loaded_tracks)
                if loaded_tracks:
                    self.listbox.SetSelection(0)
                self.lbl_track_info.SetLabel("Pista: Ninguna cargada | 00:00 / 00:00")
                self._speak(f"Playlist cargada en {self.label_name} con {len(loaded_tracks)} pistas.")
            except Exception as e:
                wx.MessageBox(f"No se pudo cargar la playlist:\n{e}", "Error", wx.OK | wx.ICON_ERROR)
        dlg.Destroy()

    def OnModeChoice(self, event=None) -> None:
        idx = self.cb_mode.GetSelection()
        if 0 <= idx < len(self.mode_keys):
            chosen = self.mode_keys[idx]
            self.player.playback_mode = chosen
            self.config.set(self.config_mode_key, chosen)
            self._speak(f"Modo de {self.label_name}: {self.cb_mode.GetStringSelection()}")

    def OnFadeChanged(self, event=None) -> None:
        enabled = self.chk_fade.GetValue()
        fade_in_ms = self.spin_fade_in.GetValue()
        fade_out_ms = self.spin_fade_out.GetValue()
        self.spin_fade_in.Enable(enabled)
        self.spin_fade_out.Enable(enabled)
        self.player.set_fade(enabled, fade_in_ms, fade_out_ms)
        self.config.set("fade_enabled", enabled)
        self.config.set("fade_in_ms", fade_in_ms)
        self.config.set("fade_out_ms", fade_out_ms)

    def OnListboxActivate(self, event=None) -> None:
        sel = self.listbox.GetSelection()
        if sel != wx.NOT_FOUND and 0 <= sel < len(self.playlist_paths):
            self.player.play(sel)
            play_cue("click")
            self._speak(f"Reproduciendo {self.label_name}: {os.path.basename(self.playlist_paths[sel])}")

    def OnListboxKeyDown(self, event) -> None:
        key = event.GetKeyCode()
        if key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self.OnListboxActivate(event)
        elif key == wx.WXK_DELETE:
            self.OnRemoveFile(event)
        else:
            event.Skip()

    def update_status(self) -> None:
        """Actualiza el texto de progreso y la selección en la lista."""
        if self.player.is_playing:
            cur, tot, name = self.player.get_progress()
            cur_str = f"{int(cur // 60):02d}:{int(cur % 60):02d}"
            tot_str = f"{int(tot // 60):02d}:{int(tot % 60):02d}"
            state = "Pausada" if self.player.is_paused else "Reproduciendo"
            self.lbl_track_info.SetLabel(f"{state}: {name} | {cur_str} / {tot_str}")

            idx = self.player.current_index
            if 0 <= idx < self.listbox.GetCount() and self.listbox.GetSelection() != idx:
                self.listbox.SetSelection(idx)
        else:
            if self.lbl_track_info.GetLabel().startswith(("Reproduciendo:", "Pausada:")):
                self.lbl_track_info.SetLabel("Pista: Detenida | 00:00 / 00:00")
