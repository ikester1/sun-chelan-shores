"""Bound standalone simulator HTTP connections without another worker or native dependency."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import socket
import threading
import time


class BoundedHTTPServer(ThreadingHTTPServer):
    """Limit active handlers and interrupt idle or expired network connections."""

    idle_seconds = 5.0
    request_seconds = 30.0
    max_handlers = 16

    def __init__(
        self, server_address: tuple[str, int], handler: type[BaseHTTPRequestHandler]
    ) -> None:
        """Track accepted connections until their handler actually exits."""
        self._requests: dict[socket.socket, float | None] = {}
        self._request_lock = threading.Lock()
        super().__init__(server_address, handler)

    def process_request(
        self, request: socket.socket | tuple[bytes, socket.socket], client_address: tuple[str, int]
    ) -> None:
        """Refuse excess connections before allocating a thread."""
        if not isinstance(request, socket.socket):
            raise TypeError("The HTTP server accepts TCP sockets only")
        with self._request_lock:
            admitted = len(self._requests) < self.max_handlers
            if admitted:
                self._requests[request] = time.monotonic() + self.request_seconds
        if not admitted:
            self.shutdown_request(request)
            return
        try:
            request.settimeout(self.idle_seconds)
            super().process_request(request, client_address)
        except BaseException:
            self._release(request)
            raise

    def process_request_thread(
        self, request: socket.socket | tuple[bytes, socket.socket], client_address: tuple[str, int]
    ) -> None:
        """Keep a slot occupied through application work as well as socket I/O."""
        if not isinstance(request, socket.socket):
            raise TypeError("The HTTP server accepts TCP sockets only")
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._release(request)

    def _release(self, request: socket.socket) -> None:
        """Release admission only after the owning handler has finished."""
        with self._request_lock:
            self._requests.pop(request, None)

    @staticmethod
    def _interrupt(request: socket.socket) -> None:
        """Interrupt buffered reads on both hosts without releasing the handler slot."""
        try:
            request.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # A handler may have closed its socket after the deadline snapshot.
        # makefile() defers socket.close() while a reader retains it. Close the
        # detached handle too, so Windows wakes a pending buffered read.
        descriptor = request.detach()
        if descriptor != -1:
            socket.close(descriptor)

    def service_actions(self) -> None:
        """Use the existing serving loop to enforce a total connection deadline."""
        now = time.monotonic()
        with self._request_lock:
            expired = [s for s, due in self._requests.items() if due is not None and due <= now]
            for request in expired:
                self._requests[request] = None
        for request in expired:
            self._interrupt(request)

    def server_close(self) -> None:
        """Interrupt partial requests when the host stops accepting connections."""
        with self._request_lock:
            requests = tuple(self._requests)
        for request in requests:
            self._interrupt(request)
        super().server_close()
