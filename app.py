"""
Punto de entrada principal de Radio Broadcaster Accesible.
"""

import sys
import os
import wx

# Asegurar que el directorio base esté en sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from radio_broadcaster.ui.main_frame import MainFrame


class RadioApp(wx.App):
    """Aplicación wxPython con soporte de accesibilidad."""

    def OnInit(self):
        self.SetAppName("RadioBroadcasterAccesible")
        self.frame = MainFrame()
        self.frame.Show(True)
        self.SetTopWindow(self.frame)
        return True


def main():
    app = RadioApp(False)
    app.MainLoop()


if __name__ == "__main__":
    main()
