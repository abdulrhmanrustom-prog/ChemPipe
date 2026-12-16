"""Local configuration registry. Dataset and execution metadata never enter its schema."""

import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .config import canonical, import_config, recommended, validate, workflow_id

UNKNOWN = "Workflow not found in the local registry. Import the original Workflow.json configuration file to reproduce this workflow."


def registry_path():
    override = os.getenv("CHEMWORKFLOW_REGISTRY")
    if override:
        return Path(override)
    if os.name == "nt":
        directory = Path(os.environ["LOCALAPPDATA"])
    else:
        directory = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return directory / "ChemWorkflow" / "workflows.sqlite3"


def checked_import(payload):
    if not isinstance(payload, dict):
        raise ValueError("Expected a workflow JSON object")
    envelope = "configuration" in payload
    src = payload["configuration"] if envelope else payload
    if not isinstance(src, dict):
        raise ValueError("Expected a configuration object")
    cfg, notice = import_config(src)
    if envelope:
        declared = payload.get("workflow_id")
        if not isinstance(declared, str) or not re.fullmatch(
            "[0-9a-fA-F]{64}", declared
        ):
            raise ValueError("Workflow.json needs its complete SHA-256 Workflow ID")
        # Verify the ID using the schema, versions and methods from the imported file.
        original = {
            **cfg,
            **{key: src[key] for key in ("schema", "versions", "methods")},
        }
        expected = hashlib.sha256(canonical(original).encode()).hexdigest()
        if expected != declared.lower():
            raise ValueError(
                "Declared Workflow ID differs from the canonical configuration hash"
            )
    return cfg, notice


class Registry:
    def __init__(self, path=None):
        self.path = Path(path) if path else registry_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS workflows (
                id TEXT PRIMARY KEY, short_id TEXT NOT NULL, configuration TEXT NOT NULL,
                name TEXT NOT NULL, registered TEXT NOT NULL)"""
            )
            db.execute("CREATE INDEX IF NOT EXISTS by_short_id ON workflows(short_id)")
        self.register(recommended())

    def register(self, config, name=""):
        cfg = validate(config)
        digest = workflow_id(cfg)
        if (
            not isinstance(name, str)
            or len(name) > 100
            or any(ord(c) < 32 for c in name)
        ):
            raise ValueError("Use a workflow name of up to 100 printable characters")
        short = "CW-" + digest[:8].upper()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """INSERT INTO workflows VALUES (?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name WHERE excluded.name!=''""",
                (
                    digest,
                    short,
                    canonical(cfg),
                    name.strip(),
                    datetime.now().astimezone().isoformat(),
                ),
            )
        return self.retrieve(digest)

    def retrieve(self, identifier):
        key = identifier.strip().upper()
        if re.fullmatch(r"[0-9A-F]{64}", key):
            predicate, param = "id=?", key.lower()
        elif re.fullmatch(r"CW-[0-9A-F]{8}", key):
            predicate, param = "short_id=?", key
        else:
            raise ValueError(
                "Enter a full 64-character SHA-256 identifier or CW- followed by eight hexadecimal digits."
            )
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                "SELECT id,short_id,configuration,name,registered FROM workflows WHERE "
                + predicate
                + " LIMIT 2",
                (param,),
            ).fetchall()
        if not rows:
            raise ValueError(UNKNOWN)
        if len(rows) > 1:
            raise ValueError(
                "Ambiguous short Workflow ID. Enter the full SHA-256 identifier."
            )
        digest, short, raw, name, date = rows[0]
        if hashlib.sha256(raw.encode()).hexdigest() != digest:
            raise ValueError("Stored configuration failed its integrity check")
        cfg = json.loads(raw)
        try:
            compatible = workflow_id(cfg) == digest
        except (ValueError, KeyError, TypeError):
            compatible = False
        return dict(
            config=cfg,
            workflow_id=digest,
            short_id=short,
            name=name,
            registered=date,
            compatible=compatible,
        )
