import sqlite3
import csv
import json
import mimetypes
import shutil
import tempfile
import threading
import time
import uuid
import webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from itertools import islice
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from .config import recommended, validate, workflow_id, import_config, FIELDS
from .registry import Registry, checked_import
from .engine import run, Cancelled
from .formats import inspect_file

STATIC = Path(__file__).parent / "static"
EXPORTS = {
    "Cleaned_Database.csv",
    "Cleaned_Database.sdf",
    "Processing_Report.csv",
    "Workflow.json",
}


def make_server(root, port=0, registry_path=None):
    registry = Registry(registry_path)
    jobs = {}
    inputs = {}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, data, status=200):
            raw = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def access(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return False
            return True

        def send_file(self, path, download=False):
            with path.open("rb") as src:
                self.send_response(200)
                self.send_header(
                    "Content-Type",
                    mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                )
                self.send_header("Content-Length", str(path.stat().st_size))
                self.send_header("X-Content-Type-Options", "nosniff")
                if download:
                    self.send_header(
                        "Content-Disposition", f'attachment; filename="{path.name}"'
                    )
                self.end_headers()
                shutil.copyfileobj(src, self.wfile)

        def do_GET(self):
            if not self.access():
                return
            parts = urlsplit(self.path).path.strip("/").split("/")
            if parts == ["defaults"]:
                self.reply(
                    dict(
                        config=recommended(),
                        descriptors=FIELDS,
                        workflow_id=workflow_id(recommended()),
                    )
                )
            elif len(parts) == 1 and parts[0] in (
                "",
                "app.js",
                "workflow.js",
                "style.css",
                "references.json",
                "chempipe.png",
                "favicon.svg",
            ):
                self.send_file(STATIC / (parts[0] or "index.html"))
            elif len(parts) >= 2 and parts[0] == "jobs" and parts[1] in jobs:
                job = jobs[parts[1]]
                if len(parts) == 2:
                    with lock:
                        state = job["state"].copy()
                    self.reply(state)
                elif (
                    len(parts) == 3
                    and parts[2] in EXPORTS
                    and job["state"]["status"] == "complete"
                    and (root / parts[1] / parts[2]).is_file()
                ):
                    self.send_file(root / parts[1] / parts[2], True)
                else:
                    self.send_error(404)
            else:
                self.send_error(404)

        def do_POST(self):
            if not self.access():
                return
            if self.headers.get("X-ChemWorkflow") != "local":
                self.send_error(403)
                return
            try:
                parsed = urlsplit(self.path)
                length = int(self.headers["Content-Length"])
                if length < 0:
                    raise ValueError("Invalid length")
                if parsed.path == "/import":
                    name = Path(parse_qs(parsed.query)["name"][0]).name
                    ext = Path(name).suffix.lower()
                    if ext not in (".csv", ".sdf", ".smi", ".smiles", ".txt"):
                        raise ValueError("Unsupported input file extension")
                    token = uuid.uuid4().hex
                    folder = root / token
                    folder.mkdir()
                    path = folder / ("source" + ext)
                    with path.open("xb") as out:
                        while length:
                            block = self.rfile.read(min(length, 1024 * 1024))
                            if not block:
                                raise ValueError("Upload interrupted")
                            out.write(block)
                            length -= len(block)
                    info = inspect_file(path)
                    inputs[token] = (path, name)
                    self.reply(dict(token=token, **info))
                    return
                if length > 1024 * 1024:
                    raise ValueError("Configuration too large")
                body = json.loads(self.rfile.read(length) or b"{}")
                if parsed.path == "/import-config":
                    cfg, notice = checked_import(body)
                    self.reply(
                        dict(
                            **registry.register(cfg, body.get("name", "")),
                            notice=notice,
                        )
                    )
                elif parsed.path == "/retrieve":
                    self.reply(registry.retrieve(body["id"]))
                elif parsed.path == "/apply":
                    cfg = validate(body)
                    self.reply(registry.register(cfg, body.get("name", "")))
                elif parsed.path == "/export-config":
                    cfg = validate(body)
                    self.reply(
                        dict(
                            configuration=cfg,
                            workflow_id=workflow_id(cfg),
                            name=body.get("name", ""),
                        )
                    )
                elif parsed.path == "/validate":
                    self.reply(validate(body))
                elif parsed.path == "/cancel":
                    jobs[body["job"]]["cancel"].set()
                    self.reply({})
                elif parsed.path == "/run":
                    cfg = validate(body["configuration"])
                    path, original_name = inputs[body["token"]]
                    token = uuid.uuid4().hex
                    cancel = threading.Event()
                    state = dict(
                        status="running", stage="Starting", processed=0, elapsed=0
                    )
                    jobs[token] = dict(state=state, cancel=cancel)

                    def update(stage, n, elapsed):
                        with lock:
                            state.update(stage=stage, processed=n, elapsed=elapsed)

                    def worker():
                        try:
                            dest = root / token
                            result = run(
                                path,
                                dest,
                                body["smiles"],
                                body["id"],
                                cfg,
                                progress=update,
                                cancelled=cancel.is_set,
                                sdf=body.get("sdf", False),
                                input_name=original_name,
                            )
                            with (dest / "Cleaned_Database.csv").open(
                                encoding="utf8", newline=""
                            ) as src:
                                preview = list(islice(csv.DictReader(src), 5))
                            registry.register(result["configuration"])
                            final = dict(
                                status="complete",
                                result=result,
                                preview=preview,
                                files=sorted(p.name for p in dest.iterdir()),
                            )
                        except Cancelled:
                            final = dict(status="cancelled")
                        except Exception as exc:
                            final = dict(
                                status="failed", error=str(exc) or type(exc).__name__
                            )
                        with lock:
                            state.update(final)

                    threading.Thread(target=worker, daemon=True).start()
                    self.reply(dict(job=token))
                else:
                    self.send_error(404)
            except (
                sqlite3.Error,
                OSError,
                ValueError,
                TypeError,
                KeyError,
                csv.Error,
                AttributeError,
            ) as exc:
                self.reply(dict(error=str(exc)), 400)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(port=0, browser=True):
    with tempfile.TemporaryDirectory(prefix="ChemWorkflow-") as folder:
        server = make_server(Path(folder), port)
        url = f"http://127.0.0.1:{server.server_port}/"
        print("ChemPipe", url, flush=True)
        if browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
