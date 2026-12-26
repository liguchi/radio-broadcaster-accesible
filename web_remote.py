"""
Servidor web local de control remoto para Radio Broadcaster Accesible.
Permite controlar la reproducción, micrófono y pisadores desde el celular o tablet en la red local.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional


HTML_PAGE = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Radio Broadcaster - Control Remoto</title>
<style>
  body { font-family: sans-serif; background: #121212; color: #f5f5f5; padding: 16px; max-width: 480px; margin: auto; }
  h1 { font-size: 1.3rem; }
  .card { background: #1e1e1e; padding: 12px; border-radius: 8px; margin-bottom: 12px; }
  button { width: 100%; padding: 12px; margin: 6px 0; font-size: 1rem; border: none; border-radius: 6px; background: #2962ff; color: #fff; cursor: pointer; }
  button.stop { background: #c62828; }
</style>
</head>
<body>
  <h1>Radio Broadcaster - Control Remoto</h1>
  <div class="card" id="status">Cargando estado...</div>
  <div class="card">
    <button onclick="cmd('play_pause')">Reproducir / Pausar Música</button>
    <button onclick="cmd('next')">Siguiente Canción</button>
    <button class="stop" onclick="cmd('stop')">Detener Música</button>
    <button onclick="cmd('toggle_mic')">Abrir / Silenciar Micrófono</button>
  </div>
  <script>
    async function refresh() {
      const r = await fetch('/api/status');
      const d = await r.json();
      document.getElementById('status').innerText =
        'Pista: ' + (d.track || 'Ninguna') + '\\n' +
        'Transmisión: ' + (d.broadcasting ? 'AL AIRE' : 'Detenida') + '\\n' +
        'Micrófono: ' + (d.mic_open ? 'ABIERTO' : 'Silenciado');
    }
    async function cmd(action) {
      await fetch('/api/cmd', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action}) });
      setTimeout(refresh, 200);
    }
    refresh();
    setInterval(refresh, 2000);
  </script>
</body>
</html>
"""


class WebRemoteServer:
    """Servidor HTTP local ligero para control remoto."""

    def __init__(self, engine, port: int = 8085):
        self.engine = engine
        self.port = port
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> bool:
        if self._server is not None:
            return True
        engine = self.engine

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_GET(self):
                if self.path == "/api/status":
                    _, _, title = engine.player.get_progress()
                    payload = json.dumps({
                        "track": title,
                        "broadcasting": engine.is_broadcasting,
                        "mic_open": engine.mic.is_mic_open,
                    }).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(payload)
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(HTML_PAGE.encode("utf-8"))

            def do_POST(self):
                if self.path == "/api/cmd":
                    length = int(self.headers.get("Content-Length", 0))
                    body = self.rfile.read(length).decode("utf-8") if length else "{}"
                    try:
                        data = json.loads(body)
                    except Exception:
                        data = {}
                    action = data.get("action", "")
                    if action == "play_pause":
                        if engine.player.is_playing:
                            engine.player.pause()
                        else:
                            engine.player.play()
                    elif action == "next":
                        engine.player.next_track()
                    elif action == "stop":
                        engine.player.stop()
                    elif action == "toggle_mic":
                        engine.toggle_mic()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')

        try:
            self._server = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            return True
        except Exception as e:
            print(f"Error al iniciar Control Remoto Web: {e}")
            self._server = None
            return False

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
            self._thread = None
