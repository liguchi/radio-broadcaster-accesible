"""
Módulo de transmisión y emisión de radio (Broadcaster).
Soporta dos modalidades:
1. Servidor HTTP Local Integrado: Permite a oyentes conectarse directamente a la máquina local o red LAN.
2. Cliente Fuente Icecast 2 / Shoutcast: Emite hacia un servidor remoto de radio en internet.
"""

import socket
import base64
import threading
import queue
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from typing import Set, Tuple, List, Optional, Callable


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """Servidor HTTP multihilo que no bloquea nuevas conexiones durante el streaming continuo."""
    daemon_threads = True
    allow_reuse_address = True


class LocalHttpBroadcaster:
    """
    Servidor de streaming HTTP integrado.
    Distribuye en tiempo real el flujo MP3 a múltiples clientes (navegadores, VLC, reproductores de red).
    """

    def __init__(self, port: int = 8000, mount_point: str = "/en_vivo.mp3", on_disconnect: Optional[Callable[[str], None]] = None):
        self.port = port
        self.mount_point = mount_point if mount_point.startswith("/") else f"/{mount_point}"
        self.is_running = False
        self._server: Optional[ThreadedHTTPServer] = None
        self._server_thread: Optional[threading.Thread] = None
        self._listeners_lock = threading.Lock()
        self._listeners: Set[queue.Queue] = set()
        self._total_bytes_sent = 0
        self._start_time: Optional[float] = None
        self.on_disconnect = on_disconnect

    def start(self) -> None:
        """Inicia el servidor HTTP de transmisión en un hilo independiente."""
        if self.is_running:
            return

        broadcaster_self = self

        class StreamHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass  # Silenciar logs en consola estándar

            def do_GET(self):
                # Aceptar tanto el punto de montaje como la raíz '/' y '/stream'
                path = self.path.split("?")[0]
                if path != broadcaster_self.mount_point and path != "/" and path != "/stream":
                    self.send_error(404, "Punto de transmisión no encontrado")
                    return

                # Cabeceras de flujo continuo de audio MP3
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/mpeg")
                    self.send_header("Server", "RadioStreamerAccesible/1.0")
                    self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                    self.send_header("Pragma", "no-cache")
                    self.send_header("Expires", "0")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Connection", "close")
                    self.end_headers()
                except Exception:
                    return

                # Registrar cola de recepción para este cliente
                client_queue = queue.Queue(maxsize=150)
                with broadcaster_self._listeners_lock:
                    broadcaster_self._listeners.add(client_queue)

                try:
                    while broadcaster_self.is_running:
                        try:
                            chunk = client_queue.get(timeout=1.0)
                            if chunk is None:  # Señal de finalización
                                break
                            self.wfile.write(chunk)
                            self.wfile.flush()
                        except queue.Empty:
                            continue
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError, socket.error):
                            break
                finally:
                    with broadcaster_self._listeners_lock:
                        broadcaster_self._listeners.discard(client_queue)

        try:
            self._server = ThreadedHTTPServer(("0.0.0.0", self.port), StreamHandler)
            self.is_running = True
            self._start_time = time.time()
            self._server_thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._server_thread.start()
        except Exception as e:
            self.is_running = False
            raise RuntimeError(f"No se pudo iniciar el servidor local en el puerto {self.port}: {e}")

    def send_chunk(self, mp3_data: bytes) -> None:
        """Distribuye el paquete MP3 a todos los clientes conectados."""
        if not self.is_running or not mp3_data:
            return

        self._total_bytes_sent += len(mp3_data)
        with self._listeners_lock:
            for q in list(self._listeners):
                try:
                    if q.full():
                        try:
                            q.get_nowait()  # Descartar bloque viejo si el cliente es lento
                        except queue.Empty:
                            pass
                    q.put_nowait(mp3_data)
                except Exception:
                    pass

    def stop(self) -> None:
        """Detiene el servidor y desconecta a los clientes."""
        self.is_running = False
        with self._listeners_lock:
            for q in self._listeners:
                try:
                    q.put_nowait(None)
                except Exception:
                    pass
            self._listeners.clear()

        if self._server:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None

    def get_listener_count(self) -> int:
        """Retorna la cantidad de oyentes actualmente conectados."""
        with self._listeners_lock:
            return len(self._listeners)

    def get_stream_urls(self) -> List[str]:
        """Obtiene las URLs accesibles para los oyentes (localhost y red local con fallback offline)."""
        urls = [f"http://localhost:{self.port}{self.mount_point}"]
        discovered_ip = None

        # 1. Intentar descubrir IP activa mediante ruta de salida
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            discovered_ip = s.getsockname()[0]
            s.close()
        except Exception:
            pass

        # 2. Si no hay conexión exterior, intentar mediante el hostname del equipo (red local offline)
        if not discovered_ip or discovered_ip == "127.0.0.1":
            try:
                host_ip = socket.gethostbyname(socket.gethostname())
                if host_ip and host_ip != "127.0.0.1":
                    discovered_ip = host_ip
            except Exception:
                pass

        if discovered_ip and discovered_ip != "127.0.0.1":
            urls.append(f"http://{discovered_ip}:{self.port}{self.mount_point}")

        return urls


class IcecastBroadcaster:
    """
    Cliente de emisión hacia servidor Icecast 2 / Shoutcast.
    Utiliza el protocolo estándar SOURCE sobre socket TCP HTTP/1.0.
    """

    def __init__(self, host: str, port: int, mount: str, password: str,
                 bitrate: int = 128, name: str = "Radio Online",
                 genre: str = "Variado", description: str = "Emisión accesible",
                 on_disconnect: Optional[Callable[[str], None]] = None):
        self.host = host.strip()
        self.port = int(port)
        self.mount = mount if mount.startswith("/") else f"/{mount}"
        self.password = password
        self.bitrate = int(bitrate)
        self.name = name
        self.genre = genre
        self.description = description
        self.on_disconnect = on_disconnect

        self.is_running = False
        self._socket: Optional[socket.socket] = None
        self._queue = queue.Queue(maxsize=150)
        self._worker_thread: Optional[threading.Thread] = None
        self._total_bytes_sent = 0
        self._start_time: Optional[float] = None
        self._last_error = ""

    def start(self) -> None:
        """Conecta con el servidor Icecast y establece el canal de emisión."""
        if self.is_running:
            return

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(10.0)

        try:
            sock.connect((self.host, self.port))

            # Credenciales en formato Base64 para Icecast (usuario estándar: source)
            auth_str = f"source:{self.password}"
            b64_auth = base64.b64encode(auth_str.encode("utf-8")).decode("ascii")

            # Cabeceras del protocolo Icecast SOURCE
            request = (
                f"SOURCE {self.mount} ICE/1.0\r\n"
                f"Authorization: Basic {b64_auth}\r\n"
                f"Content-Type: audio/mpeg\r\n"
                f"ice-name: {self.name}\r\n"
                f"ice-description: {self.description}\r\n"
                f"ice-genre: {self.genre}\r\n"
                f"ice-bitrate: {self.bitrate}\r\n"
                f"ice-public: 0\r\n"
                f"ice-audio-info: bitrate={self.bitrate};samplerate=44100;channels=2\r\n"
                f"\r\n"
            )

            sock.sendall(request.encode("utf-8"))

            # Leer respuesta del servidor
            response = b""
            while b"\r\n\r\n" not in response and len(response) < 4096:
                chunk = sock.recv(1024)
                if not chunk:
                    break
                response += chunk

            resp_text = response.decode("latin1", errors="replace")
            if "200" not in resp_text:
                if "401" in resp_text:
                    raise RuntimeError("Contraseña de Icecast incorrecta (Error 401 Unauthorized)")
                elif "403" in resp_text:
                    raise RuntimeError("Acceso denegado o punto de montaje en uso (Error 403 Forbidden)")
                else:
                    first_line = resp_text.splitlines()[0] if resp_text else "Sin respuesta"
                    raise RuntimeError(f"Respuesta inesperada de Icecast: {first_line}")

            # Conexión establecida con éxito
            self._socket = sock
            self.is_running = True
            self._start_time = time.time()
            self._worker_thread = threading.Thread(target=self._send_loop, daemon=True)
            self._worker_thread.start()

        except Exception as e:
            try:
                sock.close()
            except Exception:
                pass
            self.is_running = False
            self._last_error = str(e)
            raise e

    def _send_loop(self) -> None:
        """Bucle en segundo plano que envía los paquetes MP3 al socket Icecast."""
        try:
            while self.is_running:
                try:
                    chunk = self._queue.get(timeout=0.5)
                    if chunk is None:
                        break
                    if self._socket:
                        self._socket.sendall(chunk)
                        self._total_bytes_sent += len(chunk)
                except queue.Empty:
                    continue
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError, socket.error) as net_err:
                    self._last_error = str(net_err)
                    self.is_running = False
                    if self.on_disconnect:
                        try:
                            self.on_disconnect(f"Conexión con Icecast perdida: {net_err}")
                        except Exception:
                            pass
                    break
        finally:
            if self._socket:
                try:
                    self._socket.shutdown(socket.SHUT_RDWR)
                except Exception:
                    pass
                try:
                    self._socket.close()
                except Exception:
                    pass
                self._socket = None

    def send_chunk(self, mp3_data: bytes) -> None:
        """Encola datos MP3 para ser emitidos."""
        if not self.is_running or not mp3_data:
            return

        try:
            if self._queue.full():
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    pass
            self._queue.put_nowait(mp3_data)
        except Exception:
            pass

    def stop(self) -> None:
        """Corta la emisión y cierra la conexión con Icecast."""
        self.is_running = False
        try:
            self._queue.put_nowait(None)
        except Exception:
            pass

        if self._socket:
            try:
                self._socket.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                self._socket.close()
            except Exception:
                pass
            self._socket = None

    def get_stream_urls(self) -> List[str]:
        """Retorna la URL pública de la emisión."""
        return [f"http://{self.host}:{self.port}{self.mount}"]


class BroadcastManager:
    """Administrador centralizado de emisiones para alternar entre servidor local o Icecast."""

    def __init__(self, config, on_disconnect: Optional[Callable[[str], None]] = None):
        self.config = config
        self.current_broadcaster = None
        self.on_disconnect = on_disconnect

    def start_broadcast(self) -> Tuple[bool, str, List[str]]:
        """Inicia la emisión según el modo configurado."""
        if self.is_broadcasting():
            return True, "Ya está emitiendo", self.get_stream_urls()

        server_mode = self.config.get("server_mode", "local")

        try:
            if server_mode == "icecast":
                broadcaster = IcecastBroadcaster(
                    host=self.config.get("icecast_host", "localhost"),
                    port=int(self.config.get("icecast_port", 8000)),
                    mount=self.config.get("icecast_mount", "/en_vivo.mp3"),
                    password=self.config.get("icecast_password", "hackme"),
                    bitrate=int(self.config.get("icecast_bitrate", 128)),
                    name=self.config.get("icecast_name", "Radio Online"),
                    genre=self.config.get("icecast_genre", "Variado"),
                    description=self.config.get("icecast_description", "Radio Accesible"),
                    on_disconnect=self._handle_unexpected_disconnect,
                )
            else:
                broadcaster = LocalHttpBroadcaster(
                    port=int(self.config.get("local_server_port", 8000)),
                    mount_point=self.config.get("local_server_mount", "/en_vivo.mp3"),
                    on_disconnect=self._handle_unexpected_disconnect,
                )

            broadcaster.start()
            self.current_broadcaster = broadcaster
            urls = broadcaster.get_stream_urls()
            return True, "Emisión iniciada correctamente", urls

        except Exception as e:
            self.current_broadcaster = None
            return False, f"Error al iniciar emisión: {e}", []

    def _handle_unexpected_disconnect(self, reason: str) -> None:
        """Maneja desconexiones inesperadas notificando a la interfaz."""
        if self.on_disconnect:
            try:
                self.on_disconnect(reason)
            except Exception:
                pass

    def stop_broadcast(self) -> None:
        """Detiene la emisión en curso."""
        if self.current_broadcaster:
            self.current_broadcaster.stop()
            self.current_broadcaster = None

    def send_mp3(self, chunk: bytes) -> None:
        """Envía el fragmento MP3 al emisor activo."""
        if self.current_broadcaster and self.current_broadcaster.is_running:
            self.current_broadcaster.send_chunk(chunk)

    def is_broadcasting(self) -> bool:
        """Indica si hay una emisión activa en este momento."""
        return self.current_broadcaster is not None and self.current_broadcaster.is_running

    def get_listener_count(self) -> int:
        """Retorna oyentes si es servidor local; 0 para Icecast (o indefinido)."""
        if isinstance(self.current_broadcaster, LocalHttpBroadcaster):
            return self.current_broadcaster.get_listener_count()
        return 0

    def get_stream_urls(self) -> List[str]:
        """Obtiene las URLs de escucha."""
        if self.current_broadcaster:
            return self.current_broadcaster.get_stream_urls()
        return []
