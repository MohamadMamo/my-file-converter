"""Open My File Converter locally in the default browser."""

import argparse
import json
import re
import secrets
import shutil
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from urllib.parse import parse_qs, quote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from batch import unique_name
from converter import FORMATS, convert

WEB = Path(__file__).with_name("web")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}


class LocalApp(ThreadingHTTPServer):
    # Wait for active file operations before removing the temporary results.
    daemon_threads = False

    def __init__(self, directory: Path):
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"
        self.directory = directory
        self.results = {}
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(2)


class Handler(BaseHTTPRequestHandler):
    server: LocalApp
    timeout = 30

    def log_message(self, *args):
        # Keep filenames and download IDs out of the console.
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'none'; object-src 'none'",
        )
        super().end_headers()

    def reply(self, body, status=200, mime="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def download(self, stream, filename):
        size = stream.seek(0, 2)
        stream.seek(0)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(size))
        self.send_header(
            "Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}"
        )
        self.end_headers()
        shutil.copyfileobj(stream, self.wfile)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        url = urlsplit(self.path)
        if url.path in ASSETS:
            asset, mime = ASSETS[url.path]
            return self.reply((WEB / asset).read_bytes(), mime=mime)
        if url.path not in ("/download", "/archive"):
            return self.send_error(404)

        ids = parse_qs(url.query).get("id", [])
        with self.server.lock:
            if not ids or any(key not in self.server.results for key in ids):
                return self.send_error(404)
            results = [self.server.results[key] for key in ids]

        try:
            if url.path == "/download":
                path, name = results[0]
                with path.open("rb") as stream:
                    self.download(stream, name)
            else:
                with TemporaryFile() as stream:
                    with ZipFile(stream, "w", ZIP_DEFLATED) as bundle:
                        used = set()
                        for path, name in results:
                            bundle.write(path, unique_name(name, used))
                    self.download(stream, "converted-files.zip")
        except FileNotFoundError:
            self.send_error(404)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != self.server.origin):
            return self.send_error(403)
        url = urlsplit(self.path)
        params = parse_qs(url.query)
        if url.path == "/quit":
            self.reply({"stopped": True})
            self.server.shutdown()
            return
        if url.path == "/discard":
            with self.server.lock:
                for key in params.get("id", []):
                    result = self.server.results.pop(key, None)
                    if result:
                        result[0].unlink(missing_ok=True)
            return self.reply({})
        if url.path != "/convert":
            return self.send_error(404)
        try:
            with self.server.slots:
                result = self.convert_file(params)
        except (ValueError, OSError) as exc:
            return self.reply({"error": str(exc)}, 400)
        except Exception:
            return self.reply({"error": "Could not read this file. Check its contents."}, 500)
        self.reply(result)

    def convert_file(self, params):
        filename = params.get("name", [""])[0]
        if not filename or re.search(r'[\\/\x00-\x1f]', filename):
            raise ValueError("Invalid input filename")
        source = Path(filename)
        suffix = source.suffix.lower()
        target = "." + params.get("to", [""])[0]
        if suffix not in FORMATS or target not in FORMATS or target == suffix:
            raise ValueError("Choose two different formats from CSV, JSON and XLSX")
        length = int(self.headers.get("Content-Length", "-1"))
        if length < 0:
            raise ValueError("Missing file length")
        key = secrets.token_hex(16)
        # Client names are labels only. The server chooses all filesystem paths.
        output = self.server.directory / (key + target)
        with TemporaryDirectory(dir=self.server.directory) as work:
            incoming = Path(work) / ("input" + suffix)
            with incoming.open("xb") as stream:
                while length:
                    block = self.rfile.read(min(length, 256 * 1024))
                    if not block:
                        raise ValueError("Incomplete file")
                    stream.write(block)
                    length -= len(block)
            count = convert(incoming, output, sheet=params.get("sheet", [None])[0])

        name = re.sub(r'[<>:"|?*]', "_", source.stem) + target
        with self.server.lock:
            self.server.results[key] = (output, name)
        return {"id": key, "name": name, "rows": count, "size": output.stat().st_size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="only print the URL")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="my-file-converter-") as work:
        with LocalApp(Path(work)) as server:
            print(f"Open {server.origin}/", flush=True)
            print("Press Ctrl+C or choose Quit in the app to stop.", flush=True)
            if not args.no_browser:
                webbrowser.open(server.origin + "/")
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
