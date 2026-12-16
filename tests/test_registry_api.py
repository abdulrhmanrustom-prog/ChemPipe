import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from chemworkflow.config import recommended, workflow_id
from chemworkflow.server import make_server


class RegistrationIntegration(unittest.TestCase):
    def test_import_and_completion_register_without_prior_apply(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            server = make_server(root, registry_path=root / "registry.sqlite3")
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}"

            def request(path, data=None):
                raw = (
                    data
                    if isinstance(data, bytes)
                    else json.dumps(data).encode() if data is not None else None
                )
                with urlopen(
                    Request(url + path, data=raw, headers={"X-ChemWorkflow": "local"}),
                    timeout=20,
                ) as response:
                    return json.load(response)

            try:
                cfg = recommended()
                cfg["cap"] = 7
                key = workflow_id(cfg)
                with self.assertRaises(HTTPError):
                    request("/retrieve", dict(id=key))
                request("/import-config", dict(configuration=cfg, workflow_id=key))
                self.assertEqual(request("/retrieve", dict(id=key))["config"], cfg)
                cfg["cap"] = 5
                key = workflow_id(cfg)
                with self.assertRaises(HTTPError):
                    request("/retrieve", dict(id=key))
                token = request("/import?name=test.csv", b"id,smiles\na,CCO\n")["token"]
                job = request(
                    "/run",
                    dict(configuration=cfg, token=token, smiles="smiles", id="id"),
                )["job"]
                limit = time.monotonic() + 30
                while time.monotonic() < limit:
                    state = request("/jobs/" + job)
                    if state["status"] != "running":
                        break
                    time.sleep(0.05)
                self.assertEqual(state["status"], "complete")
                self.assertEqual(request("/retrieve", dict(id=key))["config"], cfg)
            finally:
                server.shutdown()
                thread.join()
                server.server_close()
