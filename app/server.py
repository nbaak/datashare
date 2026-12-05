import json
import mimetypes
import tempfile
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

import storage

CHUNK_SIZE = 1024 * 1024
INDEX_FILE = Path(__file__).parent / "static" / "index.html"
FILES_PREFIX = "/files/"


class ShareServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], data_dir: Path) -> None:
        super().__init__(address, ShareHandler)
        self.data_dir = data_dir


class ShareHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: ShareServer

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str = "application/json",
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: object) -> None:
        self._send_bytes(status, json.dumps(payload).encode("utf-8"))

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _rel_path(self) -> str:
        path = urlsplit(self.path).path
        return unquote(path[len(FILES_PREFIX):])

    def _is_files_route(self) -> bool:
        return urlsplit(self.path).path.startswith(FILES_PREFIX)

    def do_GET(self) -> None:
        parts = urlsplit(self.path)
        if parts.path in ("/", "/index.html"):
            self._send_bytes(
                HTTPStatus.OK,
                INDEX_FILE.read_bytes(),
                "text/html; charset=utf-8",
            )
        elif parts.path == "/api/files":
            self._list(parse_qs(parts.query).get("path", [""])[0])
        elif parts.path.startswith(FILES_PREFIX):
            self._download()
        else:
            self._send_error_json(HTTPStatus.NOT_FOUND, "not found")

    def _list(self, rel: str) -> None:
        try:
            entries = storage.list_dir(self.server.data_dir, rel)
        except (ValueError, FileNotFoundError):
            self._send_error_json(HTTPStatus.NOT_FOUND, "directory not found")
            return
        self._send_json(HTTPStatus.OK, entries)

    def _download(self) -> None:
        try:
            path = storage.find(self.server.data_dir, self._rel_path())
        except (ValueError, FileNotFoundError):
            self._send_error_json(HTTPStatus.NOT_FOUND, "not found")
            return
        if path.is_dir():
            self._send_zip(path)
            return
        if not path.is_file():
            self._send_error_json(HTTPStatus.NOT_FOUND, "not found")
            return
        content_type = (
            mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        )
        with open(path, "rb") as handle:
            self._stream(handle, path.stat().st_size, content_type, path.name)

    def _send_zip(self, directory: Path) -> None:
        with tempfile.TemporaryFile() as tmp:
            try:
                self._build_zip(tmp, directory)
            except OSError:
                self._send_error_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR, "zip creation failed"
                )
                return
            size = tmp.tell()
            tmp.seek(0)
            self._stream(
                tmp, size, "application/zip", f"{directory.name}.zip"
            )

    @staticmethod
    def _build_zip(tmp, directory: Path) -> None:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as archive:
            for path, arcname, is_dir in storage.iter_zip_entries(directory):
                if is_dir:
                    archive.mkdir(arcname)
                else:
                    archive.write(path, arcname)

    def _stream(
        self, source, size: int, content_type: str, filename: str
    ) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(size))
        self.send_header(
            "Content-Disposition",
            f"attachment; filename*=UTF-8''{quote(filename)}",
        )
        self.end_headers()
        try:
            while chunk := source.read(CHUNK_SIZE):
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def do_PUT(self) -> None:
        if not self._is_files_route():
            self._send_error_json(HTTPStatus.NOT_FOUND, "not found")
            return
        length_header = self.headers.get("Content-Length")
        if length_header is None or not length_header.isdigit():
            self._send_error_json(
                HTTPStatus.LENGTH_REQUIRED, "Content-Length required"
            )
            self.close_connection = True
            return
        try:
            target = storage.prepare_upload(
                self.server.data_dir, self._rel_path()
            )
        except ValueError:
            self._send_error_json(HTTPStatus.BAD_REQUEST, "invalid path")
            self.close_connection = True
            return
        except OSError:
            self._send_error_json(HTTPStatus.CONFLICT, "cannot create path")
            self.close_connection = True
            return
        size = self._receive(target, int(length_header))
        if size is None:
            self.close_connection = True
            return
        self._send_json(
            HTTPStatus.CREATED,
            {
                "name": target.name,
                "path": target.relative_to(self.server.data_dir).as_posix(),
                "size": size,
            },
        )

    def _receive(self, target: Path, length: int) -> int | None:
        part_path = target.with_name(target.name + storage.PART_SUFFIX)
        remaining = length
        try:
            with open(part_path, "wb") as handle:
                while remaining > 0:
                    chunk = self.rfile.read(min(CHUNK_SIZE, remaining))
                    if not chunk:
                        raise ConnectionError("upload interrupted")
                    handle.write(chunk)
                    remaining -= len(chunk)
            part_path.rename(target)
        except (ConnectionError, OSError):
            part_path.unlink(missing_ok=True)
            return None
        return length

    def do_DELETE(self) -> None:
        if not self._is_files_route():
            self._send_error_json(HTTPStatus.NOT_FOUND, "not found")
            return
        try:
            storage.delete(self.server.data_dir, self._rel_path())
        except (ValueError, FileNotFoundError):
            self._send_error_json(HTTPStatus.NOT_FOUND, "not found")
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Content-Length", "0")
        self.end_headers()
