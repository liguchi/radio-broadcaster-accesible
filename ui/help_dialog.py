"""
Diálogo accesible de ayuda y atajos de teclado para lectores de pantalla.
"""

import wx
from ..accessibility import setup_accessible_control


HELP_TEXT = """=== GUÍA DE ACCESIBILIDAD Y ATAJOS DE TECLADO ===

Radio Broadcaster Accesible está diseñado para ser utilizado al 100% mediante el teclado y lectores de pantalla (NVDA, JAWS, Narrador de Windows).

--- ATAJOS GLOBALES DE TRANSMISIÓN Y MEZCLA ---
• F5: Iniciar o Detener la transmisión de radio.
• F6: Abrir o Silenciar el micrófono (Alternar micrófono al aire).
• Ctrl + D: Activar o Desactivar atenuación automática (Ducking).
  Cuando está activa, la música baja automáticamente de volumen cuando hablas por el micrófono.
• F2: Abrir configuración del servidor (Servidor local o Icecast 2).
• F3: Abrir selección de dispositivos de audio (Micrófono y Auriculares).
• F1: Abrir esta ventana de ayuda.

--- CONTROL DE VOLÚMENES INDEPENDIENTES ---
• Ctrl + Flecha Arriba: Subir volumen de música (+5%).
• Ctrl + Flecha Abajo: Bajar volumen de música (-5%).
• Alt + Flecha Arriba: Subir volumen de micrófono (+5%).
• Alt + Flecha Abajo: Bajar volumen de micrófono (-5%).
• Shift + Flecha Arriba: Subir volumen de monitoreo local (+5%).
• Shift + Flecha Abajo: Bajar volumen de monitoreo local (-5%).
(Los controles deslizantes también pueden ajustarse con flechas izquierda/derecha cuando tienen el foco).

--- CONTROL DE MÚSICA Y LISTA DE REPRODUCCIÓN ---
• Ctrl + O: Añadir archivos de audio a la lista (WAV, MP3, FLAC, OGG, etc.).
• F7: Reproducir o Pausar la música.
• F8: Detener la música y volver al inicio de la pista.
• F9: Pasar a la pista siguiente.
• F10: Volver a la pista anterior.
• Tecla Supr (Delete): Eliminar la canción seleccionada de la lista.
• Tecla Enter o Espacio sobre la lista: Reproducir la pista seleccionada.

--- SEÑALES SONORAS TÁCTILES (EARCONS) ---
El programa emite tonos breves que te informan el estado al instante sin necesidad de mirar la pantalla:
• Tono agudo ascendente: Micrófono abierto (estás al aire).
• Tono descendente: Micrófono silenciado.
• Acorde musical ascendente: Emisión de radio conectada y en vivo.
• Acorde grave descendente: Emisión detenida.
• Clic de avance: Cambio de canción en la lista.

--- MODOS DE TRANSMISIÓN DISPONIBLES ---
1. Servidor Local Integrado: Ideal para emitir en tu casa, estudio o red local WiFi. Los oyentes pueden conectarse usando VLC, Windows Media Player o un navegador web con la dirección URL mostrada en el programa.
2. Servidor Icecast 2 / Shoutcast: Para conectar tu emisora con servidores de radio en internet. Introduce el Host, Puerto, Punto de montaje y Contraseña en la ventana de configuración (F2).
"""


class HelpDialog(wx.Dialog):
    """Ventana de ayuda totalmente accesible para lectores de pantalla."""

    def __init__(self, parent):
        super().__init__(parent, title="Ayuda y Atajos de Teclado", style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self.InitUI()
        self.SetMinSize((550, 480))
        self.CentreOnParent()

    def InitUI(self):
        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        self.txt_help = wx.TextCtrl(
            panel,
            value=HELP_TEXT,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.HSCROLL | wx.BORDER_SUNKEN
        )
        setup_accessible_control(
            self.txt_help,
            "Contenido de ayuda y atajos de teclado",
            "Usa las flechas de dirección para leer la información de accesibilidad y atajos."
        )

        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_close = wx.Button(panel, wx.ID_CANCEL, label="&Cerrar ayuda (Esc)")
        setup_accessible_control(self.btn_close, "Cerrar ayuda", "Cierra la ventana de ayuda y regresa a la radio.")
        btn_sizer.AddStretchSpacer()
        btn_sizer.Add(self.btn_close, 0)

        sizer.Add(self.txt_help, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(btn_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        panel.SetSizer(sizer)
        self.txt_help.SetFocus()
