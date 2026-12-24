"""
Diálogo accesible de configuración de servidor de transmisión.
Permite configurar el Servidor Local Integrado o Servidor Icecast 2 / Shoutcast.
"""

import wx
from ..accessibility import setup_accessible_control, get_speaker


class ServerConfigDialog(wx.Dialog):
    """Diálogo accesible para configurar los parámetros de emisión de radio."""

    def __init__(self, parent, config):
        super().__init__(parent, title="Configuración del Servidor de Transmisión", style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self.config = config
        self.speaker = get_speaker()

        self.InitUI()
        self.SetMinSize((480, 520))
        self.CentreOnParent()

    def InitUI(self):
        panel = wx.Panel(self)
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # 1. Selección de modo de servidor
        mode_box = wx.StaticBox(panel, label="&Modalidad de Emisión")
        mode_sizer = wx.StaticBoxSizer(mode_box, wx.VERTICAL)

        self.rb_local = wx.RadioButton(mode_box, label="&Servidor Local Integrado (Escucha directa en red local o VLC)", style=wx.RB_GROUP)
        self.rb_icecast = wx.RadioButton(mode_box, label="&Servidor Icecast 2 / Shoutcast (Emisión en internet)")

        current_mode = self.config.get("server_mode", "local")
        if current_mode == "icecast":
            self.rb_icecast.SetValue(True)
        else:
            self.rb_local.SetValue(True)

        setup_accessible_control(self.rb_local, "Servidor Local Integrado", "Permite transmitir directamente desde tu ordenador sin requerir un servidor externo.")
        setup_accessible_control(self.rb_icecast, "Servidor Icecast o Shoutcast", "Conecta con una emisora externa o servidor en internet.")

        mode_sizer.Add(self.rb_local, 0, wx.ALL, 5)
        mode_sizer.Add(self.rb_icecast, 0, wx.ALL, 5)
        main_sizer.Add(mode_sizer, 0, wx.EXPAND | wx.ALL, 10)

        # 2. Configuración Servidor Local
        self.local_box = wx.StaticBox(panel, label="Ajustes de Servidor &Local")
        local_sizer = wx.StaticBoxSizer(self.local_box, wx.VERTICAL)

        grid_local = wx.FlexGridSizer(2, 2, 8, 10)
        grid_local.AddGrowableCol(1, 1)

        lbl_loc_port = wx.StaticText(self.local_box, label="&Puerto local:")
        self.txt_local_port = wx.SpinCtrl(self.local_box, min=1024, max=65535, initial=int(self.config.get("local_server_port", 8000)))
        setup_accessible_control(self.txt_local_port, "Puerto local", "Puerto TCP para la transmisión local. Por defecto 8000.")

        lbl_loc_mount = wx.StaticText(self.local_box, label="Punto de &montaje:")
        self.txt_local_mount = wx.TextCtrl(self.local_box, value=self.config.get("local_server_mount", "/en_vivo.mp3"))
        setup_accessible_control(self.txt_local_mount, "Punto de montaje local", "Ruta de acceso a la transmisión, por ejemplo /en_vivo.mp3")

        grid_local.Add(lbl_loc_port, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_local.Add(self.txt_local_port, 1, wx.EXPAND)
        grid_local.Add(lbl_loc_mount, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_local.Add(self.txt_local_mount, 1, wx.EXPAND)

        local_sizer.Add(grid_local, 0, wx.EXPAND | wx.ALL, 5)
        main_sizer.Add(local_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # 3. Configuración Servidor Icecast
        self.ice_box = wx.StaticBox(panel, label="Ajustes de Servidor &Icecast / Shoutcast")
        ice_sizer = wx.StaticBoxSizer(self.ice_box, wx.VERTICAL)

        grid_ice = wx.FlexGridSizer(7, 2, 8, 10)
        grid_ice.AddGrowableCol(1, 1)

        lbl_ice_host = wx.StaticText(self.ice_box, label="&Servidor / Host:")
        self.txt_ice_host = wx.TextCtrl(self.ice_box, value=self.config.get("icecast_host", "localhost"))
        setup_accessible_control(self.txt_ice_host, "Servidor o Host Icecast", "Dirección IP o dominio del servidor de radio.")

        lbl_ice_port = wx.StaticText(self.ice_box, label="P&uerto Icecast:")
        self.txt_ice_port = wx.SpinCtrl(self.ice_box, min=1, max=65535, initial=int(self.config.get("icecast_port", 8000)))
        setup_accessible_control(self.txt_ice_port, "Puerto Icecast", "Puerto del servidor Icecast, comúnmente 8000.")

        lbl_ice_mount = wx.StaticText(self.ice_box, label="Punto de m&ontaje:")
        self.txt_ice_mount = wx.TextCtrl(self.ice_box, value=self.config.get("icecast_mount", "/en_vivo.mp3"))
        setup_accessible_control(self.txt_ice_mount, "Punto de montaje Icecast", "Punto de montaje como /live o /stream.")

        lbl_ice_pass = wx.StaticText(self.ice_box, label="&Contraseña de fuente:")
        self.txt_ice_pass = wx.TextCtrl(self.ice_box, value=self.config.get("icecast_password", "hackme"), style=wx.TE_PASSWORD)
        setup_accessible_control(self.txt_ice_pass, "Contraseña de fuente", "Contraseña del usuario source de Icecast.")

        lbl_ice_bitrate = wx.StaticText(self.ice_box, label="Calidad de audio (&Bitrate):")
        self.cb_bitrate = wx.Choice(self.ice_box, choices=["96 kbps", "128 kbps (Recomendado)", "160 kbps", "192 kbps", "256 kbps", "320 kbps"])
        curr_bitrate = int(self.config.get("icecast_bitrate", 128))
        bitrate_map = {96: 0, 128: 1, 160: 2, 192: 3, 256: 4, 320: 5}
        self.cb_bitrate.SetSelection(bitrate_map.get(curr_bitrate, 1))
        setup_accessible_control(self.cb_bitrate, "Bitrate de codificación MP3", "Tasa de compresión en kilobits por segundo.")

        lbl_ice_name = wx.StaticText(self.ice_box, label="&Nombre de la emisora:")
        self.txt_ice_name = wx.TextCtrl(self.ice_box, value=self.config.get("icecast_name", "Radio Accesible Online"))
        setup_accessible_control(self.txt_ice_name, "Nombre de la emisora", "Título público de la estación de radio.")

        lbl_ice_genre = wx.StaticText(self.ice_box, label="&Género musical:")
        self.txt_ice_genre = wx.TextCtrl(self.ice_box, value=self.config.get("icecast_genre", "Variado"))
        setup_accessible_control(self.txt_ice_genre, "Género musical", "Estilo o temática de la emisión.")

        grid_ice.Add(lbl_ice_host, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_ice.Add(self.txt_ice_host, 1, wx.EXPAND)
        grid_ice.Add(lbl_ice_port, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_ice.Add(self.txt_ice_port, 1, wx.EXPAND)
        grid_ice.Add(lbl_ice_mount, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_ice.Add(self.txt_ice_mount, 1, wx.EXPAND)
        grid_ice.Add(lbl_ice_pass, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_ice.Add(self.txt_ice_pass, 1, wx.EXPAND)
        grid_ice.Add(lbl_ice_bitrate, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_ice.Add(self.cb_bitrate, 1, wx.EXPAND)
        grid_ice.Add(lbl_ice_name, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_ice.Add(self.txt_ice_name, 1, wx.EXPAND)
        grid_ice.Add(lbl_ice_genre, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_ice.Add(self.txt_ice_genre, 1, wx.EXPAND)

        ice_sizer.Add(grid_ice, 0, wx.EXPAND | wx.ALL, 5)
        main_sizer.Add(ice_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # 4. Botones Guardar y Cancelar
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_save = wx.Button(panel, wx.ID_OK, label="&Guardar configuración")
        self.btn_cancel = wx.Button(panel, wx.ID_CANCEL, label="&Cancelar")

        setup_accessible_control(self.btn_save, "Guardar configuración", "Aplica los cambios y cierra el diálogo.")
        setup_accessible_control(self.btn_cancel, "Cancelar", "Descarta los cambios y regresa a la ventana principal.")

        btn_sizer.AddStretchSpacer()
        btn_sizer.Add(self.btn_save, 0, wx.RIGHT, 10)
        btn_sizer.Add(self.btn_cancel, 0)
        main_sizer.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 10)

        panel.SetSizer(main_sizer)

        # Eventos
        self.rb_local.Bind(wx.EVT_RADIOBUTTON, self.OnModeChange)
        self.rb_icecast.Bind(wx.EVT_RADIOBUTTON, self.OnModeChange)
        self.btn_save.Bind(wx.EVT_BUTTON, self.OnSave)

        self.UpdateFieldsState()

    def OnModeChange(self, event):
        self.UpdateFieldsState()
        mode_str = "Servidor Local" if self.rb_local.GetValue() else "Servidor Icecast"
        self.speaker.announce(f"Modalidad seleccionada: {mode_str}")

    def UpdateFieldsState(self):
        is_icecast = self.rb_icecast.GetValue()
        self.txt_ice_host.Enable(is_icecast)
        self.txt_ice_port.Enable(is_icecast)
        self.txt_ice_mount.Enable(is_icecast)
        self.txt_ice_pass.Enable(is_icecast)
        self.cb_bitrate.Enable(is_icecast)
        self.txt_ice_name.Enable(is_icecast)
        self.txt_ice_genre.Enable(is_icecast)

        self.txt_local_port.Enable(not is_icecast)
        self.txt_local_mount.Enable(not is_icecast)

    def OnSave(self, event):
        mode = "icecast" if self.rb_icecast.GetValue() else "local"
        self.config.set("server_mode", mode, auto_save=False)

        # Guardar local
        self.config.set("local_server_port", self.txt_local_port.GetValue(), auto_save=False)
        loc_mount = self.txt_local_mount.GetValue().strip()
        if not loc_mount.startswith("/"):
            loc_mount = "/" + loc_mount
        self.config.set("local_server_mount", loc_mount, auto_save=False)

        # Guardar Icecast
        self.config.set("icecast_host", self.txt_ice_host.GetValue().strip(), auto_save=False)
        self.config.set("icecast_port", self.txt_ice_port.GetValue(), auto_save=False)
        ice_mount = self.txt_ice_mount.GetValue().strip()
        if not ice_mount.startswith("/"):
            ice_mount = "/" + ice_mount
        self.config.set("icecast_mount", ice_mount, auto_save=False)
        self.config.set("icecast_password", self.txt_ice_pass.GetValue(), auto_save=False)

        bitrates = [96, 128, 160, 192, 256, 320]
        sel_idx = self.cb_bitrate.GetSelection()
        self.config.set("icecast_bitrate", bitrates[sel_idx] if 0 <= sel_idx < len(bitrates) else 128, auto_save=False)
        self.config.set("icecast_name", self.txt_ice_name.GetValue().strip(), auto_save=False)
        self.config.set("icecast_genre", self.txt_ice_genre.GetValue().strip(), auto_save=False)

        self.config.save()
        self.speaker.announce("Configuración de servidor guardada correctamente", sound_cue="success")
        self.EndModal(wx.ID_OK)
