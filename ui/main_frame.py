"""
Ventana principal accesible para Radio Broadcaster.
Control integral de transmisión, micrófono con señales sonoras,
reproducción de música local y volúmenes independientes.
"""

import os
import wx
from typing import List, Optional

from ..config import get_config
from ..accessibility import get_speaker, setup_accessible_control
from ..audio_engine import AudioEngine
from .server_dialog import ServerConfigDialog
from .devices_dialog import DevicesDialog
from .help_dialog import HelpDialog
from .playlist_panel import PlaylistPanel
from .mic_effects_dialog import MicEffectsDialog
from .events_dialog import EventsDialog
from ..event_manager import EventManager
from ..web_remote import WebRemoteServer
from .soundboard_panel import SoundboardPanel


# Identificadores de comandos y atajos de teclado
ID_TRANSMIT = 2001
ID_MIC = 2002
ID_DUCKING = 2003
ID_PLAY_PAUSE = 2004
ID_STOP = 2005
ID_NEXT = 2006
ID_PREV = 2007
ID_ADD_FILES = 2008
ID_REMOVE_FILE = 2009
ID_CLEAR_LIST = 2010
ID_CONFIG_SERVER = 2011
ID_CONFIG_DEVICES = 2012
ID_HELP_SHORTCUTS = 2013
ID_VOL_MUSIC_UP = 2014
ID_VOL_MUSIC_DOWN = 2015
ID_VOL_MIC_UP = 2016
ID_VOL_MIC_DOWN = 2017
ID_VOL_MON_UP = 2018
ID_VOL_MON_DOWN = 2019
ID_SHARE_URL = 2020
ID_MIC_EFFECTS = 2021
ID_EVENTS = 2022
ID_RECORD = 2023
ID_HISTORY = 2024
ID_AUTODJ = 2025
ID_CHECK_LEVELS = 2026
ID_NORMALIZE = 2026
ID_SCENE_LIVE = 2027
ID_SCENE_MUSIC = 2028
ID_SCENE_INTERVIEW = 2029
ID_SILENCE_DET = 2030
ID_WEB_REMOTE = 2031
ID_SPEAK_TIME = 2032
ID_MASTER_EQ = 2033
ID_QUEUE_NEXT = 2034
ID_KARAOKE = 2022
ID_EXPORT_PROFILE = 2023
ID_IMPORT_PROFILE = 2024
ID_SOUNDBOARD_STOP_ALL = 2025
ID_SOUNDBOARD_BASE = 3000
ID_PISADORES_BASE = 4000


class MainFrame(wx.Frame):
    """Ventana principal de la estación de radio accesible."""

    def __init__(self):
        super().__init__(None, title="Radio Broadcaster Accesible", size=(840, 720))
        self.config = get_config()
        self.speaker = get_speaker(self)
        self.engine = AudioEngine(self.config)

        # Estado previo de transmisión para detectar desconexiones remotas
        self._was_broadcasting: bool = False
        self._current_stream_urls: List[str] = []

        # Vincular callbacks del motor de audio
        self.engine.on_track_change = self.OnEngineTrackChanged
        self.engine.on_error = self.OnEngineError
        self.engine.on_disconnect = self.OnEngineDisconnect

        self.InitUI()
        self.SetupAccelerators()
        self.SetupTimer()

        # Iniciar motor de audio
        self.engine.start()
        self.event_manager = EventManager(
            self.engine,
            self.config,
            on_event_triggered=self._on_scheduled_event,
        )
        self.event_manager.start()
        self.web_remote = WebRemoteServer(self.engine, port=int(self.config.get("web_remote_port", 8085)))
        if self.config.get("web_remote_enabled", False):
            self.web_remote.start()

        # Cargar listas previas si existen
        self.music_panel.load_saved_playlist()
        self.tandas_panel.load_saved_playlist()

        self.speaker.announce("Radio Broadcaster Accesible listo. Presiona F1 para consultar los atajos de teclado.")

    def InitUI(self):
        # 1. Menú principal accesible
        self.CreateMenuBar()

        # 2. Barra de estado accesible (3 secciones)
        self.statusbar = self.CreateStatusBar(3)
        self.statusbar.SetStatusWidths([240, 200, -1])
        self.statusbar.SetStatusText("Emisión: Detenida", 0)
        self.statusbar.SetStatusText("Micrófono: Silenciado", 1)
        self.statusbar.SetStatusText("Música: En espera", 2)

        panel = wx.Panel(self)
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # -------------------------------------------------------------
        # SECCIÓN 1: Control de Emisión y Micrófono
        # -------------------------------------------------------------
        box_stream = wx.StaticBox(panel, label="&Control de Emisión y Transmisión")
        sizer_stream = wx.StaticBoxSizer(box_stream, wx.VERTICAL)

        row_buttons = wx.BoxSizer(wx.HORIZONTAL)

        self.btn_broadcast = wx.Button(box_stream, ID_TRANSMIT, label="&Transmitir en Vivo (F5)", size=(-1, 40))
        font_btn = self.btn_broadcast.GetFont()
        font_btn.SetWeight(wx.FONTWEIGHT_BOLD)
        self.btn_broadcast.SetFont(font_btn)
        setup_accessible_control(self.btn_broadcast, "Transmitir en Vivo (F5)", "Inicia o detiene la transmisión hacia los oyentes.")

        self.btn_mic = wx.Button(box_stream, ID_MIC, label="&Abrir Micrófono (F6)", size=(-1, 40))
        self.btn_mic.SetFont(font_btn)
        setup_accessible_control(self.btn_mic, "Abrir Micrófono (F6)", "Abre o silencia el micrófono para salir al aire con señales sonoras.")

        self.btn_mic_effects = wx.Button(box_stream, ID_MIC_EFFECTS, label="&Efectos de Mic...", size=(-1, 40))
        setup_accessible_control(
            self.btn_mic_effects,
            "Efectos de Micrófono",
            "Abre la configuración de ecualizador, compresor y reverb en tiempo real.",
        )

        row_buttons.Add(self.btn_broadcast, 1, wx.RIGHT | wx.EXPAND, 8)
        row_buttons.Add(self.btn_mic, 1, wx.RIGHT | wx.EXPAND, 8)
        row_buttons.Add(self.btn_mic_effects, 0, wx.EXPAND, 0)
        sizer_stream.Add(row_buttons, 0, wx.EXPAND | wx.ALL, 5)

        # Opciones de mezcla y monitoreo
        row_opts = wx.BoxSizer(wx.HORIZONTAL)
        self.chk_ducking = wx.CheckBox(box_stream, ID_DUCKING, label="&Atenuar música automáticamente al hablar (Ducking - Ctrl+D)")
        self.chk_ducking.SetValue(self.config.get("ducking_enabled", True))
        setup_accessible_control(self.chk_ducking, "Atenuación automática de música", "Baja automáticamente el volumen de la música mientras el micrófono está abierto.")

        self.chk_mon_mic = wx.CheckBox(box_stream, label="Escuchar &micrófono en mis auriculares")
        self.chk_mon_mic.SetValue(self.config.get("monitor_mic", False))
        setup_accessible_control(self.chk_mon_mic, "Escuchar micrófono en auriculares", "Desactivado por defecto para evitar retroalimentación en auriculares.")

        self.chk_karaoke = wx.CheckBox(box_stream, ID_KARAOKE, label="Modo &Karaoke (Ctrl+K)")
        self.chk_karaoke.SetValue(self.config.get("karaoke_enabled", False))
        setup_accessible_control(self.chk_karaoke, "Modo Karaoke", "Baja el volumen de la pista para cantar encima con los efectos del micrófono.")

        row_opts.Add(self.chk_ducking, 0, wx.RIGHT, 15)
        row_opts.Add(self.chk_mon_mic, 0, wx.RIGHT, 15)
        row_opts.Add(self.chk_karaoke, 0)
        sizer_stream.Add(row_opts, 0, wx.ALL, 5)

        # Etiqueta de URL de transmisión y botón para compartir
        row_url = wx.BoxSizer(wx.HORIZONTAL)
        self.lbl_stream_url = wx.StaticText(box_stream, label="URL para oyentes: (Emisión detenida)")
        setup_accessible_control(self.lbl_stream_url, "Dirección URL para oyentes")

        self.btn_share_url = wx.Button(box_stream, ID_SHARE_URL, label="&Compartir URL")
        self.btn_share_url.Disable()
        setup_accessible_control(
            self.btn_share_url,
            "Compartir URL de emisión",
            "Copia la dirección URL de la transmisión en vivo al portapapeles para compartirla.",
        )

        row_url.Add(self.lbl_stream_url, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        row_url.Add(self.btn_share_url, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer_stream.Add(row_url, 0, wx.EXPAND | wx.ALL, 5)

        main_sizer.Add(sizer_stream, 0, wx.EXPAND | wx.ALL, 8)

        # -------------------------------------------------------------
        # SECCIÓN 2: Control de Volúmenes Independientes
        # -------------------------------------------------------------
        box_vol = wx.StaticBox(panel, label="&Volúmenes Independientes de Fuentes de Audio")
        sizer_vol = wx.StaticBoxSizer(box_vol, wx.VERTICAL)

        grid_vol = wx.FlexGridSizer(4, 3, 6, 10)
        grid_vol.AddGrowableCol(1, 1)

        # Fila 1: Volumen de Música
        lbl_v_music = wx.StaticText(box_vol, label="Volumen &Música (Ctrl+Arriba/Abajo):")
        init_v_mus = self.config.get("music_volume", 80)
        self.slider_music = wx.Slider(box_vol, value=init_v_mus, minValue=0, maxValue=100, style=wx.SL_HORIZONTAL)
        self.lbl_v_music_val = wx.StaticText(box_vol, label=f"{init_v_mus} %", size=(50, -1))
        setup_accessible_control(self.slider_music, f"Volumen de música: {init_v_mus}%", "Ajusta el volumen de las canciones de 0 a 100%. Usa Ctrl+Arriba o Ctrl+Abajo.")

        grid_vol.Add(lbl_v_music, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_vol.Add(self.slider_music, 1, wx.EXPAND)
        grid_vol.Add(self.lbl_v_music_val, 0, wx.ALIGN_CENTER_VERTICAL)

        # Fila 1b: Volumen de Tandas
        lbl_v_tandas = wx.StaticText(box_vol, label="Volumen &Tandas:")
        init_v_tandas = self.config.get("tandas_volume", 80)
        self.slider_tandas = wx.Slider(box_vol, value=init_v_tandas, minValue=0, maxValue=100, style=wx.SL_HORIZONTAL)
        self.lbl_v_tandas_val = wx.StaticText(box_vol, label=f"{init_v_tandas} %", size=(50, -1))
        setup_accessible_control(self.slider_tandas, f"Volumen de tandas: {init_v_tandas}%", "Ajusta el volumen de las tandas comerciales de 0 a 100%.")

        grid_vol.Add(lbl_v_tandas, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_vol.Add(self.slider_tandas, 1, wx.EXPAND)
        grid_vol.Add(self.lbl_v_tandas_val, 0, wx.ALIGN_CENTER_VERTICAL)

        # Fila 2: Volumen de Micrófono
        lbl_v_mic = wx.StaticText(box_vol, label="Volumen Micró&fono (Alt+Arriba/Abajo):")
        init_v_mic = self.config.get("mic_volume", 100)
        self.slider_mic = wx.Slider(box_vol, value=init_v_mic, minValue=0, maxValue=150, style=wx.SL_HORIZONTAL)
        self.lbl_v_mic_val = wx.StaticText(box_vol, label=f"{init_v_mic} %", size=(50, -1))
        setup_accessible_control(self.slider_mic, f"Volumen de micrófono: {init_v_mic}%", "Ajusta el volumen y ganancia de tu voz de 0 a 150%. Usa Alt+Arriba o Alt+Abajo.")

        grid_vol.Add(lbl_v_mic, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_vol.Add(self.slider_mic, 1, wx.EXPAND)
        grid_vol.Add(self.lbl_v_mic_val, 0, wx.ALIGN_CENTER_VERTICAL)

        # Fila 3: Volumen de Monitoreo Local
        lbl_v_mon = wx.StaticText(box_vol, label="Volumen &Monitoreo Auriculares (Shift+Arriba/Abajo):")
        init_v_mon = self.config.get("monitor_volume", 80)
        self.slider_mon = wx.Slider(box_vol, value=init_v_mon, minValue=0, maxValue=100, style=wx.SL_HORIZONTAL)
        self.lbl_v_mon_val = wx.StaticText(box_vol, label=f"{init_v_mon} %", size=(50, -1))
        setup_accessible_control(self.slider_mon, f"Volumen de monitoreo: {init_v_mon}%", "Ajusta el volumen de retorno en tus auriculares sin afectar la transmisión.")

        grid_vol.Add(lbl_v_mon, 0, wx.ALIGN_CENTER_VERTICAL)
        grid_vol.Add(self.slider_mon, 1, wx.EXPAND)
        grid_vol.Add(self.lbl_v_mon_val, 0, wx.ALIGN_CENTER_VERTICAL)

        sizer_vol.Add(grid_vol, 0, wx.EXPAND | wx.ALL, 5)
        main_sizer.Add(sizer_vol, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # -------------------------------------------------------------
        # SECCIÓN 3: Reproductores Simultáneos (Música y Tandas)
        # -------------------------------------------------------------
        sizer_lists = wx.BoxSizer(wx.HORIZONTAL)

        self.music_panel = PlaylistPanel(
            panel,
            title="&Reproductor de Música",
            label_name="música",
            player=self.engine.player,
            config=self.config,
            config_playlist_key="playlist",
            config_mode_key="playback_mode",
            speech_enabled_fn=lambda: bool(self.config.get("speech_enabled", True)),
        )
        self.tandas_panel = PlaylistPanel(
            panel,
            title="Reproductor de &Tandas",
            label_name="tandas",
            player=self.engine.tandas_player,
            config=self.config,
            config_playlist_key="tandas_playlist",
            config_mode_key="tandas_playback_mode",
            speech_enabled_fn=lambda: bool(self.config.get("speech_enabled", True)),
        )

        sizer_lists.Add(self.music_panel, 1, wx.EXPAND | wx.RIGHT, 6)
        sizer_lists.Add(self.tandas_panel, 1, wx.EXPAND)
        main_sizer.Add(sizer_lists, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # -------------------------------------------------------------
        # SECCIÓN 4: Botonera de Efectos (Samples)
        # -------------------------------------------------------------
        box_sb = wx.StaticBox(panel, label="&Botonera de Efectos (Disparo en Tiempo Real)")
        sizer_sb = wx.StaticBoxSizer(box_sb, wx.VERTICAL)
        self.soundboard_panel = SoundboardPanel(
            box_sb,
            engine=self.engine,
            config=self.config,
            on_shortcuts_changed=self.SetupAccelerators,
        )
        sizer_sb.Add(self.soundboard_panel, 1, wx.EXPAND | wx.ALL, 4)
        main_sizer.Add(sizer_sb, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # Panel de Gestor de Pisadores (con ducking automático y atajos)
        box_pis = wx.StaticBox(panel, label="Gestor de &Pisadores (con atenuación automática)")
        sizer_pis = wx.StaticBoxSizer(box_pis, wx.VERTICAL)
        self.pisadores_panel = SoundboardPanel(
            box_pis,
            self.engine,
            self.config,
            on_shortcuts_changed=self.SetupAccelerators,
            board_attr="pisadores",
        )
        sizer_pis.Add(self.pisadores_panel, 1, wx.EXPAND | wx.ALL, 4)
        main_sizer.Add(sizer_pis, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        panel.SetSizer(main_sizer)

        # -------------------------------------------------------------
        # Enlace de eventos de controles
        # -------------------------------------------------------------
        self.btn_broadcast.Bind(wx.EVT_BUTTON, self.OnToggleBroadcast)
        self.btn_mic.Bind(wx.EVT_BUTTON, self.OnToggleMic)
        self.btn_mic_effects.Bind(wx.EVT_BUTTON, self.OnMicEffects)
        self.chk_karaoke.Bind(wx.EVT_CHECKBOX, self.OnToggleKaraoke)
        self.Bind(wx.EVT_MENU, self.OnToggleKaraoke, id=ID_KARAOKE)
        self.btn_share_url.Bind(wx.EVT_BUTTON, self.OnShareUrl)
        self.chk_ducking.Bind(wx.EVT_CHECKBOX, self.OnToggleDucking)
        self.chk_mon_mic.Bind(wx.EVT_CHECKBOX, self.OnToggleMonMic)

        self.slider_music.Bind(wx.EVT_SLIDER, self.OnSliderMusic)
        self.slider_tandas.Bind(wx.EVT_SLIDER, self.OnSliderTandas)
        self.slider_mic.Bind(wx.EVT_SLIDER, self.OnSliderMic)
        self.slider_mon.Bind(wx.EVT_SLIDER, self.OnSliderMon)

        self.Bind(wx.EVT_CLOSE, self.OnClose)

    def CreateMenuBar(self):
        menubar = wx.MenuBar()

        # Menú Archivo
        menu_file = wx.Menu()
        menu_file.Append(ID_ADD_FILES, "&Añadir archivos de audio...\tCtrl+O", "Añade canciones a la lista de reproducción")
        menu_file.Append(ID_CLEAR_LIST, "&Limpiar lista de reproducción", "Elimina todas las canciones de la lista")
        menu_file.AppendSeparator()
        menu_file.Append(ID_EXPORT_PROFILE, "&Exportar Perfil de Configuración...", "Guarda toda la configuración actual en un archivo JSON")
        menu_file.Append(ID_IMPORT_PROFILE, "&Importar Perfil de Configuración...", "Carga una configuración guardada desde un archivo JSON")
        menu_file.AppendSeparator()
        item_exit = menu_file.Append(wx.ID_EXIT, "&Salir del programa\tAlt+F4", "Cierra el transmisor de radio")
        menubar.Append(menu_file, "&Archivo")

        # Menú Emisión
        menu_stream = wx.Menu()
        menu_stream.Append(ID_TRANSMIT, "&Transmitir / Detener transmisión\tF5", "Alterna la transmisión en vivo")
        menu_stream.Append(ID_MIC, "&Abrir / Silenciar Micrófono\tF6", "Alterna el micrófono al aire")
        menu_stream.Append(ID_DUCKING, "A&tenuación automática de música (Ducking)\tCtrl+D", "Alterna la atenuación de música al hablar")
        menu_stream.AppendSeparator()
        menu_stream.Append(ID_CONFIG_SERVER, "&Configuración del Servidor de Transmisión...\tF2", "Configura Servidor Local o Icecast")
        menu_stream.Append(ID_EVENTS, "Gestor de &Eventos...\tF7", "Programa eventos automáticos por horario")
        menu_stream.Append(ID_RECORD, "&Grabar Programa (WAV)...\tF8", "Graba la mezcla final de transmisión a un archivo WAV")
        self.menu_item_autodj = menu_stream.AppendCheckItem(ID_AUTODJ, "Modo &Auto-DJ (Tanda cada 3 canciones)", "Inserta una tanda automáticamente cada N canciones")
        self.menu_item_autodj.Check(bool(self.config.get("autodj_enabled", False)))
        menu_stream.Append(ID_HISTORY, "Ver &Historial de Emisión...", "Muestra el registro de pistas emitidas")
        menu_stream.Append(ID_CHECK_LEVELS, "Consultar &Niveles de Audio (Vúmetro)\tCtrl+L", "Anuncia por voz los niveles actuales en dB")
        self.menu_item_silence = menu_stream.AppendCheckItem(ID_SILENCE_DET, "Detector de &Silencios (5s)", "Avanza de pista si detecta silencio prolongado al aire")
        self.menu_item_silence.Check(bool(self.config.get("silence_detector_enabled", False)))
        self.menu_item_web = menu_stream.AppendCheckItem(ID_WEB_REMOTE, "Control Remoto &Web (Puerto 8085)", "Habilita el control remoto desde el navegador en red local")
        self.menu_item_web.Check(bool(self.config.get("web_remote_enabled", False)))
        menu_stream.Append(ID_SPEAK_TIME, "Anunciar &Hora Actual\tF9", "Lee la hora actual por voz")
        menu_stream.Append(ID_QUEUE_NEXT, "Marcar Pista Seleccionada como &Siguiente (Cue)", "Pone la pista seleccionada como próxima en sonar")
        menubar.Append(menu_stream, "&Emisión")

        # Menú Audio
        menu_audio = wx.Menu()
        menu_audio.Append(ID_CONFIG_DEVICES, "&Dispositivos de Entrada y Salida (Tarjetas de sonido)...\tF3", "Selecciona micrófono y auriculares")
        menu_audio.AppendSeparator()
        self.menu_item_norm = menu_audio.AppendCheckItem(ID_NORMALIZE, "&Normalización Automática de Pistas (AGC)", "Nivela el volumen entre canciones")
        self.menu_item_norm.Check(bool(self.config.get("auto_normalize", True)))
        self.menu_item_master_eq = menu_audio.AppendCheckItem(ID_MASTER_EQ, "Ecualizador &Master (Realce)", "Aplica realce de graves y agudos a la salida master")
        self.menu_item_master_eq.Check(bool(self.config.get("master_eq_enabled", False)))
        menu_audio.AppendSeparator()
        menu_audio.Append(ID_SCENE_LIVE, "Escena Rápida: &Programa en Vivo", "Activa ducking y desactiva karaoke")
        menu_audio.Append(ID_SCENE_MUSIC, "Escena Rápida: &Música Continua", "Activa Auto-DJ y desactiva micrófono")
        menu_audio.Append(ID_SCENE_INTERVIEW, "Escena Rápida: &Entrevista", "Activa ducking y normalización")
        menu_audio.AppendSeparator()
        menu_audio.Append(ID_VOL_MUSIC_UP, "Subir volumen de música (+5%)\tCtrl+Up")
        menu_audio.Append(ID_VOL_MUSIC_DOWN, "Bajar volumen de música (-5%)\tCtrl+Down")
        menu_audio.Append(ID_VOL_MIC_UP, "Subir volumen de micrófono (+5%)\tAlt+Up")
        menu_audio.Append(ID_VOL_MIC_DOWN, "Bajar volumen de micrófono (-5%)\tAlt+Down")
        menu_audio.Append(ID_VOL_MON_UP, "Subir volumen de monitoreo (+5%)\tShift+Up")
        menu_audio.Append(ID_VOL_MON_DOWN, "Bajar volumen de monitoreo (-5%)\tShift+Down")
        menubar.Append(menu_audio, "A&udio")

        # Menú Ayuda
        menu_help = wx.Menu()
        menu_help.Append(ID_HELP_SHORTCUTS, "&Atajos de Teclado y Accesibilidad...\tF1", "Abre la guía de ayuda accesible")
        item_about = menu_help.Append(wx.ID_ABOUT, "Acerca &de Radio Broadcaster...", "Información de la aplicación")
        menubar.Append(menu_help, "A&yuda")

        self.SetMenuBar(menubar)

        # Enlace de eventos de menú
        self.Bind(wx.EVT_MENU, self.OnToggleBroadcast, id=ID_TRANSMIT)
        self.Bind(wx.EVT_MENU, self.OnToggleMic, id=ID_MIC)
        self.Bind(wx.EVT_MENU, self.OnToggleDucking, id=ID_DUCKING)
        self.Bind(wx.EVT_MENU, self.OnConfigServer, id=ID_CONFIG_SERVER)
        self.Bind(wx.EVT_MENU, self.OnEvents, id=ID_EVENTS)
        self.Bind(wx.EVT_MENU, self.OnToggleRecord, id=ID_RECORD)
        self.Bind(wx.EVT_MENU, self.OnToggleAutoDJ, id=ID_AUTODJ)
        self.Bind(wx.EVT_MENU, self.OnShowHistory, id=ID_HISTORY)
        self.Bind(wx.EVT_MENU, self.OnCheckLevels, id=ID_CHECK_LEVELS)
        self.Bind(wx.EVT_MENU, self.OnToggleNormalize, id=ID_NORMALIZE)
        self.Bind(wx.EVT_MENU, lambda e: self.ApplyScene("live"), id=ID_SCENE_LIVE)
        self.Bind(wx.EVT_MENU, lambda e: self.ApplyScene("music"), id=ID_SCENE_MUSIC)
        self.Bind(wx.EVT_MENU, lambda e: self.ApplyScene("interview"), id=ID_SCENE_INTERVIEW)
        self.Bind(wx.EVT_MENU, self.OnToggleSilenceDetector, id=ID_SILENCE_DET)
        self.Bind(wx.EVT_MENU, self.OnToggleWebRemote, id=ID_WEB_REMOTE)
        self.Bind(wx.EVT_MENU, self.OnSpeakTime, id=ID_SPEAK_TIME)
        self.Bind(wx.EVT_MENU, self.OnToggleMasterEQ, id=ID_MASTER_EQ)
        self.Bind(wx.EVT_MENU, self.OnQueueNext, id=ID_QUEUE_NEXT)
        self.Bind(wx.EVT_MENU, self.OnConfigDevices, id=ID_CONFIG_DEVICES)
        self.Bind(wx.EVT_MENU, self.OnAddFiles, id=ID_ADD_FILES)
        self.Bind(wx.EVT_MENU, self.OnClearList, id=ID_CLEAR_LIST)
        self.Bind(wx.EVT_MENU, self.OnHelp, id=ID_HELP_SHORTCUTS)
        self.Bind(wx.EVT_MENU, self.OnExportProfile, id=ID_EXPORT_PROFILE)
        self.Bind(wx.EVT_MENU, self.OnImportProfile, id=ID_IMPORT_PROFILE)
        self.Bind(wx.EVT_MENU, lambda e: self.engine.soundboard.stop_all(), id=ID_SOUNDBOARD_STOP_ALL)
        self.Bind(wx.EVT_MENU, self._on_soundboard_shortcut, id=ID_SOUNDBOARD_BASE, id2=ID_SOUNDBOARD_BASE + 200)
        self.Bind(wx.EVT_MENU, lambda e: self.Close(), item_exit)
        self.Bind(wx.EVT_MENU, self.OnAbout, item_about)

        # Atajos de volumen en menú
        self.Bind(wx.EVT_MENU, lambda e: self.AdjustVolume("music", +5), id=ID_VOL_MUSIC_UP)
        self.Bind(wx.EVT_MENU, lambda e: self.AdjustVolume("music", -5), id=ID_VOL_MUSIC_DOWN)
        self.Bind(wx.EVT_MENU, lambda e: self.AdjustVolume("mic", +5), id=ID_VOL_MIC_UP)
        self.Bind(wx.EVT_MENU, lambda e: self.AdjustVolume("mic", -5), id=ID_VOL_MIC_DOWN)
        self.Bind(wx.EVT_MENU, lambda e: self.AdjustVolume("mon", +5), id=ID_VOL_MON_UP)
        self.Bind(wx.EVT_MENU, lambda e: self.AdjustVolume("mon", -5), id=ID_VOL_MON_DOWN)

    def SetupAccelerators(self):
        """Configura la tabla de aceleradores globales para acceso instantáneo con teclado."""
        entries = [
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F1, ID_HELP_SHORTCUTS),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F2, ID_CONFIG_SERVER),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F3, ID_CONFIG_DEVICES),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F5, ID_TRANSMIT),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F6, ID_MIC),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F7, ID_PLAY_PAUSE),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F8, ID_STOP),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F9, ID_NEXT),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F10, ID_PREV),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('O'), ID_ADD_FILES),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('D'), ID_DUCKING),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('K'), ID_KARAOKE),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, ord('L'), ID_CHECK_LEVELS),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, wx.WXK_UP, ID_VOL_MUSIC_UP),
            wx.AcceleratorEntry(wx.ACCEL_CTRL, wx.WXK_DOWN, ID_VOL_MUSIC_DOWN),
            wx.AcceleratorEntry(wx.ACCEL_ALT, wx.WXK_UP, ID_VOL_MIC_UP),
            wx.AcceleratorEntry(wx.ACCEL_ALT, wx.WXK_DOWN, ID_VOL_MIC_DOWN),
            wx.AcceleratorEntry(wx.ACCEL_SHIFT, wx.WXK_UP, ID_VOL_MON_UP),
            wx.AcceleratorEntry(wx.ACCEL_SHIFT, wx.WXK_DOWN, ID_VOL_MON_DOWN),
            wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_F12, ID_SOUNDBOARD_STOP_ALL),
        ]

        # Atajos dinámicos de la botonera de efectos
        for idx, sample in enumerate(self.engine.soundboard.samples):
            if idx > 200:
                break
            sc = (sample.get("shortcut") or "").strip()
            if not sc:
                continue
            entry = self._parse_shortcut(sc, ID_SOUNDBOARD_BASE + idx)
            if entry is not None:
                entries.append(entry)

        for idx, sample in enumerate(self.engine.pisadores.samples):
            sc = sample.get("shortcut", "")
            if not sc:
                continue
            entry = self._parse_shortcut(sc, ID_PISADORES_BASE + idx)
            if entry:
                entries.append(entry)
                cmd_id = ID_PISADORES_BASE + idx
                self.Bind(wx.EVT_MENU, lambda e, i=idx: self.engine.pisadores.play_sample(i), id=cmd_id)

        accel = wx.AcceleratorTable(entries)
        self.SetAcceleratorTable(accel)

    def _on_soundboard_shortcut(self, event):
        idx = event.GetId() - ID_SOUNDBOARD_BASE
        self.engine.soundboard.play_sample(idx)

    @staticmethod
    def _parse_shortcut(shortcut: str, cmd_id: int) -> Optional[wx.AcceleratorEntry]:
        """Convierte una cadena como 'Ctrl+1' o 'F11' en wx.AcceleratorEntry."""
        parts = [p.strip() for p in shortcut.split("+") if p.strip()]
        if not parts:
            return None
        flags = wx.ACCEL_NORMAL
        key_str = parts[-1].upper()
        for mod in parts[:-1]:
            m = mod.upper()
            if m == "CTRL":
                flags |= wx.ACCEL_CTRL
            elif m == "ALT":
                flags |= wx.ACCEL_ALT
            elif m == "SHIFT":
                flags |= wx.ACCEL_SHIFT

        if key_str.startswith("F") and key_str[1:].isdigit():
            f_num = int(key_str[1:])
            if 1 <= f_num <= 12:
                return wx.AcceleratorEntry(flags, wx.WXK_F1 + f_num - 1, cmd_id)
        elif key_str == "SPACE":
            return wx.AcceleratorEntry(flags, wx.WXK_SPACE, cmd_id)
        elif len(key_str) == 1:
            return wx.AcceleratorEntry(flags, ord(key_str), cmd_id)
        return None

    def SetupTimer(self):
        """Temporizador periódico (250 ms) para refrescar tiempo y oyentes."""
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.OnTimerTick, self.timer)
        self.timer.Start(250)

    # -------------------------------------------------------------
    # Gestión de Emisión y Micrófono
    # -------------------------------------------------------------

    def OnToggleBroadcast(self, event):
        """Inicia o detiene la transmisión de radio."""
        is_active, msg, urls = self.engine.toggle_broadcast()

        if is_active:
            self._was_broadcasting = True
            self._current_stream_urls = list(urls) if urls else []
            self.btn_share_url.Enable(bool(self._current_stream_urls))
            self.btn_broadcast.SetLabel("&Detener Emisión (F5)")
            setup_accessible_control(self.btn_broadcast, "Detener Emisión (F5)", "Detiene la transmisión en vivo.")
            self.SetTitle("Radio Broadcaster Accesible - [¡EN EL AIRE!]")
            url_str = " | ".join(urls) if urls else "Conectado a Icecast"
            self.lbl_stream_url.SetLabel(f"URL de escucha en vivo: {url_str}")
            self.statusbar.SetStatusText("Emisión: EN EL AIRE", 0)
            self.speaker.announce(f"Transmisión iniciada. {url_str}", sound_cue="stream_start")
        else:
            self._was_broadcasting = False
            self._current_stream_urls = []
            self.btn_share_url.Disable()
            self.btn_broadcast.SetLabel("&Transmitir en Vivo (F5)")
            setup_accessible_control(self.btn_broadcast, "Transmitir en Vivo (F5)", "Inicia la transmisión hacia los oyentes.")
            self.SetTitle("Radio Broadcaster Accesible - [Detenido]")
            self.lbl_stream_url.SetLabel("URL para oyentes: (Emisión detenida)")
            self.statusbar.SetStatusText("Emisión: Detenida", 0)
            self.speaker.announce("Transmisión detenida", sound_cue="stream_stop")

    def OnShareUrl(self, event):
        """Copia al portapapeles la URL de la emisión en vivo para compartirla."""
        if not self._current_stream_urls:
            self.speaker.announce("No hay ninguna emisión activa para compartir.", interrupt=True)
            return

        url_to_copy = "\n".join(self._current_stream_urls)
        if wx.TheClipboard.Open():
            try:
                wx.TheClipboard.SetData(wx.TextDataObject(url_to_copy))
                wx.TheClipboard.Flush()
            finally:
                wx.TheClipboard.Close()
            self.speaker.announce(f"URL copiada al portapapeles: {url_to_copy}", interrupt=True)
        else:
            self.speaker.announce(
                "No se pudo acceder al portapapeles para copiar la URL.",
                sound_cue="error",
                interrupt=True,
            )

    def OnExportProfile(self, event):
        """Exporta la configuración actual a un archivo JSON de perfil."""
        with wx.FileDialog(
            self,
            "Exportar Perfil de Configuración",
            defaultFile="perfil_radio.json",
            wildcard="Perfiles JSON (*.json)|*.json",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                try:
                    self.config.export_profile(dlg.GetPath())
                    self.speaker.announce("Perfil de configuración exportado correctamente", interrupt=True)
                except Exception as e:
                    self.speaker.announce(f"Error al exportar perfil: {e}", sound_cue="error", interrupt=True)

    def OnImportProfile(self, event):
        """Importa un perfil de configuración desde un archivo JSON y actualiza el motor."""
        with wx.FileDialog(
            self,
            "Importar Perfil de Configuración",
            wildcard="Perfiles JSON (*.json)|*.json",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                try:
                    self.config.import_profile(dlg.GetPath())
                    self.engine.set_music_volume(int(self.config.get("music_volume", 80)))
                    self.engine.set_tandas_volume(int(self.config.get("tandas_volume", 80)))
                    self.engine.set_mic_volume(int(self.config.get("mic_volume", 100)))
                    self.engine.set_monitor_volume(int(self.config.get("monitor_volume", 80)))
                    self.engine.set_soundboard_volume(int(self.config.get("soundboard_volume", 90)))
                    self.engine.set_ducking(bool(self.config.get("ducking_enabled", True)))
                    self.engine.set_monitor_mic(bool(self.config.get("monitor_mic", False)))
                    self.engine.set_karaoke(bool(self.config.get("karaoke_enabled", False)))
                    self.engine.mic_effects.load_settings(self.config.get("mic_effects", {}))
                    self.engine.soundboard.load_from_config()

                    self.chk_ducking.SetValue(bool(self.config.get("ducking_enabled", True)))
                    self.chk_mon_mic.SetValue(bool(self.config.get("monitor_mic", False)))
                    self.chk_karaoke.SetValue(bool(self.config.get("karaoke_enabled", False)))
                    self.slider_music.SetValue(int(self.config.get("music_volume", 80)))
                    self.slider_tandas.SetValue(int(self.config.get("tandas_volume", 80)))
                    self.slider_mic.SetValue(int(self.config.get("mic_volume", 100)))
                    self.slider_mon.SetValue(int(self.config.get("monitor_volume", 80)))
                    self.soundboard_panel.refresh_list()
                    self.soundboard_panel.refresh_volume()
                    self.SetupAccelerators()

                    self.speaker.announce("Perfil de configuración importado y aplicado correctamente", interrupt=True)
                except Exception as e:
                    self.speaker.announce(f"Error al importar perfil: {e}", sound_cue="error", interrupt=True)

    def OnToggleKaraoke(self, event):
        """Activa o desactiva el modo karaoke (baja la pista para cantar con efectos)."""
        if event.GetEventType() == wx.EVT_MENU.typeId:
            new_val = not self.chk_karaoke.GetValue()
            self.chk_karaoke.SetValue(new_val)
        else:
            new_val = self.chk_karaoke.GetValue()
        self.engine.set_karaoke(new_val)
        estado = "activado" if new_val else "desactivado"
        self.speaker.announce(f"Modo Karaoke {estado}", interrupt=True)

    def OnMicEffects(self, event):
        """Abre el diálogo de efectos de micrófono en tiempo real."""
        with MicEffectsDialog(self, self.engine, self.config) as dlg:
            dlg.ShowModal()

    def OnEvents(self, event=None):
        """Abre el Gestor de Eventos Programados."""
        with EventsDialog(self, self.event_manager, self.config) as dlg:
            dlg.ShowModal()

    def OnToggleRecord(self, event=None):
        """Inicia o detiene la grabación en vivo (WAV)."""
        if self.engine.is_recording:
            self.engine.stop_recording()
            self.speaker.announce("Grabación detenida", interrupt=True)
            return
        from datetime import datetime
        default_name = f"programa_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"
        dlg = wx.FileDialog(
            self,
            "Guardar grabación del programa",
            defaultFile=default_name,
            wildcard="Archivo WAV (*.wav)|*.wav",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        )
        if dlg.ShowModal() == wx.ID_OK:
            path = dlg.GetPath()
            if self.engine.start_recording(path):
                self.speaker.announce("Grabación iniciada", interrupt=True)
            else:
                self.speaker.announce("Error al iniciar la grabación", interrupt=True)
        dlg.Destroy()

    def OnToggleAutoDJ(self, event=None):
        enabled = self.menu_item_autodj.IsChecked()
        self.config.set("autodj_enabled", enabled)
        estado = "activado" if enabled else "desactivado"
        self.speaker.announce(f"Modo Auto-DJ {estado}", interrupt=True)

    def OnToggleNormalize(self, event=None):
        enabled = self.menu_item_norm.IsChecked()
        self.engine.player.auto_normalize = enabled
        self.config.set("auto_normalize", enabled)
        estado = "activada" if enabled else "desactivada"
        self.speaker.announce(f"Normalización automática {estado}", interrupt=True)

    def OnCheckLevels(self, event=None):
        """Anuncia por voz los niveles actuales de micrófono, música y salida maestra en dB."""
        mic_db = round(self.engine.mic_level_db, 1)
        mus_db = round(self.engine.music_level_db, 1)
        mst_db = round(self.engine.master_level_db, 1)
        clip_msg = " ¡Atención, posible saturación!" if mst_db > -0.5 else " sin saturación"
        self.speaker.announce(
            f"Niveles: Micrófono {mic_db} dB, Música {mus_db} dB, Salida Maestra {mst_db} dB,{clip_msg}",
            interrupt=True,
        )

    def OnShowHistory(self, event=None):
        history = "\n".join(self.engine.broadcast_history) if self.engine.broadcast_history else "No hay registros de emisión aún."
        dlg = wx.MessageDialog(self, history, "Historial de Emisión", wx.OK | wx.ICON_INFORMATION)
        dlg.ShowModal()
        dlg.Destroy()

    def ApplyScene(self, scene: str):
        if scene == "live":
            self.engine.set_ducking(True)
            self.engine.set_karaoke(False)
            self.speaker.announce("Escena Programa en Vivo activada", interrupt=True)
        elif scene == "music":
            self.config.set("autodj_enabled", True)
            self.menu_item_autodj.Check(True)
            if self.engine.mic.is_mic_open:
                self.OnToggleMic(None)
            self.speaker.announce("Escena Música Continua activada", interrupt=True)
        elif scene == "interview":
            self.engine.set_ducking(True)
            self.engine.player.auto_normalize = True
            self.menu_item_norm.Check(True)
            self.speaker.announce("Escena Entrevista activada", interrupt=True)

    def OnToggleSilenceDetector(self, event=None):
        enabled = self.menu_item_silence.IsChecked()
        self.config.set("silence_detector_enabled", enabled)
        self.speaker.announce(f"Detector de silencios {'activado' if enabled else 'desactivado'}", interrupt=True)

    def OnToggleWebRemote(self, event=None):
        enabled = self.menu_item_web.IsChecked()
        self.config.set("web_remote_enabled", enabled)
        if enabled:
            if self.web_remote.start():
                self.speaker.announce(f"Control remoto web iniciado en puerto {self.web_remote.port}", interrupt=True)
            else:
                self.menu_item_web.Check(False)
                self.speaker.announce("No se pudo iniciar el control remoto web", interrupt=True)
        else:
            self.web_remote.stop()
            self.speaker.announce("Control remoto web detenido", interrupt=True)

    def OnSpeakTime(self, event=None):
        from datetime import datetime
        now = datetime.now()
        self.speaker.announce(f"Son las {now.hour} horas y {now.minute} minutos", interrupt=True)

    def OnToggleMasterEQ(self, event=None):
        enabled = self.menu_item_master_eq.IsChecked()
        self.engine.master_eq.eq_enabled = enabled
        self.config.set("master_eq_enabled", enabled)
        self.speaker.announce(f"Ecualizador master {'activado' if enabled else 'desactivado'}", interrupt=True)

    def OnQueueNext(self, event=None):
        idx = self.music_panel.listbox.GetSelection()
        if idx >= 0 and self.engine.player.queue_track(idx):
            self.speaker.announce("Pista marcada como siguiente", interrupt=True)
        else:
            self.speaker.announce("Seleccioná una pista de música primero", interrupt=True)

    def _on_scheduled_event(self, ev):
        """Notifica en la UI cuando se dispara un evento programado."""
        wx.CallAfter(self.speaker.announce, f"Evento programado: {ev.get('name', '')}")

    def OnToggleMic(self, event):
        """Abre o silencia el micrófono con confirmación sonora."""
        is_open = self.engine.toggle_mic()
        if is_open:
            self.btn_mic.SetLabel("&Silenciar Micrófono (F6)")
            setup_accessible_control(self.btn_mic, "Silenciar Micrófono (F6)", "Cierra el micrófono.")
            self.statusbar.SetStatusText("Micrófono: ABIERTO (Al aire)", 1)
            self.speaker.announce("Micrófono abierto, estás al aire", sound_cue="mic_on", interrupt=True)
        else:
            self.btn_mic.SetLabel("&Abrir Micrófono (F6)")
            setup_accessible_control(self.btn_mic, "Abrir Micrófono (F6)", "Abre el micrófono para salir al aire.")
            self.statusbar.SetStatusText("Micrófono: Silenciado", 1)
            self.speaker.announce("Micrófono silenciado", sound_cue="mic_off", interrupt=True)

    def OnToggleDucking(self, event):
        """
        Alterna la atenuación automática de música.
        Maneja correctamente tanto el clic sobre el checkbox como el atajo de menú Ctrl+D.
        """
        if event and hasattr(event, "GetEventType") and event.GetEventType() == wx.wxEVT_MENU:
            new_val = not self.chk_ducking.GetValue()
            self.chk_ducking.SetValue(new_val)
        else:
            new_val = self.chk_ducking.GetValue()

        self.engine.set_ducking(new_val)
        cue = "ducking_on" if new_val else "ducking_off"
        state_str = "activada" if new_val else "desactivada"
        self.speaker.announce(f"Atenuación automática de música {state_str}", sound_cue=cue)

    def OnToggleMonMic(self, event):
        """Activa o desactiva la auto-escucha de micrófono en monitoreo."""
        val = self.chk_mon_mic.GetValue()
        self.engine.set_monitor_mic(val)
        state_str = "activada" if val else "desactivada"
        self.speaker.announce(f"Auto-escucha de micrófono en auriculares {state_str}")

    # -------------------------------------------------------------
    # Gestión de Volúmenes Independientes
    # -------------------------------------------------------------

    def OnSliderMusic(self, event):
        val = self.slider_music.GetValue()
        self.engine.set_music_volume(val)
        self.lbl_v_music_val.SetLabel(f"{val} %")
        setup_accessible_control(self.slider_music, f"Volumen de música: {val}%")

    def OnSliderTandas(self, event):
        val = self.slider_tandas.GetValue()
        self.engine.set_tandas_volume(val)
        self.lbl_v_tandas_val.SetLabel(f"{val} %")
        setup_accessible_control(self.slider_tandas, f"Volumen de tandas: {val}%")

    def OnSliderMic(self, event):
        val = self.slider_mic.GetValue()
        self.engine.set_mic_volume(val)
        self.lbl_v_mic_val.SetLabel(f"{val} %")
        setup_accessible_control(self.slider_mic, f"Volumen de micrófono: {val}%")

    def OnSliderMon(self, event):
        val = self.slider_mon.GetValue()
        self.engine.set_monitor_volume(val)
        self.lbl_v_mon_val.SetLabel(f"{val} %")
        setup_accessible_control(self.slider_mon, f"Volumen de monitoreo: {val}%")

    def AdjustVolume(self, source: str, delta: int):
        """Ajusta el volumen en saltos de 5% mediante atajos de teclado y lo verbaliza."""
        if source == "music":
            cur = self.slider_music.GetValue()
            new_val = max(0, min(100, cur + delta))
            self.slider_music.SetValue(new_val)
            self.OnSliderMusic(None)
            self.speaker.announce(f"Música: {new_val}%", sound_cue="volume_change", interrupt=True)
        elif source == "mic":
            cur = self.slider_mic.GetValue()
            new_val = max(0, min(150, cur + delta))
            self.slider_mic.SetValue(new_val)
            self.OnSliderMic(None)
            self.speaker.announce(f"Micrófono: {new_val}%", sound_cue="volume_change", interrupt=True)
        elif source == "mon":
            cur = self.slider_mon.GetValue()
            new_val = max(0, min(100, cur + delta))
            self.slider_mon.SetValue(new_val)
            self.OnSliderMon(None)
            self.speaker.announce(f"Monitoreo: {new_val}%", sound_cue="volume_change", interrupt=True)

    # -------------------------------------------------------------
    # Reproductor y Lista de Pistas
    # -------------------------------------------------------------

    def OnAddFiles(self, event):
        self.music_panel.OnAddFiles(event)

    def OnPlayPause(self, event):
        self.music_panel.OnPlayPause(event)

    def OnStop(self, event):
        self.music_panel.OnStop(event)

    def OnNext(self, event):
        self.music_panel.OnNext(event)

    def OnPrev(self, event):
        self.music_panel.OnPrev(event)

    def OnRemoveFile(self, event):
        self.music_panel.OnRemoveFile(event)

    def OnClearList(self, event):
        self.music_panel.OnClearList(event)

    def OnEngineTrackChanged(self):
        wx.CallAfter(self.music_panel.update_status)

    def OnEngineError(self, message: str):
        """Callback invocado ante errores del reproductor."""
        wx.CallAfter(self.speaker.announce, f"Atención: {message}", "error")

    def OnEngineDisconnect(self, reason: str):
        """Callback invocado si la conexión con el servidor cae inesperadamente."""
        wx.CallAfter(self._handle_unexpected_stream_drop, reason)

    def _handle_unexpected_stream_drop(self, reason: str):
        self._was_broadcasting = False
        self._current_stream_urls = []
        self.btn_share_url.Disable()
        self.btn_broadcast.SetLabel("&Transmitir en Vivo (F5)")
        setup_accessible_control(self.btn_broadcast, "Transmitir en Vivo (F5)", "Inicia la transmisión hacia los oyentes.")
        self.SetTitle("Radio Broadcaster Accesible - [Detenido]")
        self.lbl_stream_url.SetLabel("URL para oyentes: (Emisión desconectada)")
        self.statusbar.SetStatusText("Emisión: Desconectada", 0)
        self.speaker.announce(f"Aviso importante: La transmisión se ha detenido. {reason}", sound_cue="error")

    # -------------------------------------------------------------
    # Temporizador y Actualizaciones Periódicas
    # -------------------------------------------------------------

    def OnTimerTick(self, event):
        # 1. Supervisar estado de emisión y detectar desconexiones silenciosas
        is_broadcasting_now = self.engine.broadcaster.is_broadcasting()

        if self._was_broadcasting and not is_broadcasting_now:
            # La emisión se cayó inesperadamente en segundo plano
            self._handle_unexpected_stream_drop("Conexión perdida.")
        elif is_broadcasting_now:
            self._was_broadcasting = True
            listeners = self.engine.broadcaster.get_listener_count()
            listener_text = f" ({listeners} oyentes)" if listeners > 0 else ""
            self.statusbar.SetStatusText(f"Emisión: EN EL AIRE{listener_text}", 0)

        # 2. Actualizar estado de reproductores (Música y Tandas)
        self.music_panel.update_status()
        self.tandas_panel.update_status()
        if self.engine.player.is_playing:
            cur, tot, name = self.engine.player.get_progress()
            cur_str = f"{int(cur // 60):02d}:{int(cur % 60):02d}"
            self.statusbar.SetStatusText(f"Música: {name} ({cur_str})", 2)

    # -------------------------------------------------------------
    # Diálogos de Configuración y Ayuda
    # -------------------------------------------------------------

    def OnConfigServer(self, event):
        """Abre la ventana de configuración del servidor."""
        dlg = ServerConfigDialog(self, self.config)
        dlg.ShowModal()
        dlg.Destroy()

    def OnConfigDevices(self, event):
        """Abre la ventana de configuración de tarjetas de sonido."""
        dlg = DevicesDialog(self, self.config, self.engine)
        dlg.ShowModal()
        dlg.Destroy()

    def OnHelp(self, event):
        """Abre la guía accesible de atajos de teclado."""
        dlg = HelpDialog(self)
        dlg.ShowModal()
        dlg.Destroy()

    def OnAbout(self, event):
        """Muestra información sobre la aplicación."""
        info = wx.adv.AboutDialogInfo()
        info.SetName("Radio Broadcaster Accesible")
        info.SetVersion("1.0.0")
        info.SetDescription(
            "Emisora y mezclador de radio accesible con wxPython.\n"
            "Diseñado para transmisiones en vivo con lectores de pantalla.\n"
            "Permite transmitir música local y micrófono con volúmenes independientes,\n"
            "atenuación automática (Ducking) y compatibilidad con Icecast 2 y Servidor Local."
        )
        info.SetCopyright("(C) 2026 - Accesibilidad para Todos")
        wx.adv.AboutBox(info)

    def set_status(self, text: str):
        """Permite que el módulo de accesibilidad actualice la barra de estado de forma segura."""
        if hasattr(self, "statusbar") and self.statusbar:
            self.statusbar.SetStatusText(text, 0)

    def OnClose(self, event):
        if hasattr(self, "event_manager"):
            self.event_manager.stop()
        if hasattr(self, "web_remote"):
            self.web_remote.stop()
        """Cierre limpio de recursos de audio y guardado final."""
        if self.timer.IsRunning():
            self.timer.Stop()
        self.engine.stop()
        self.config.save()
        self.Destroy()
