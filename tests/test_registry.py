from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from rdkit import Chem
from rdkit.Chem import rdMolDescriptors
from chemworkflow.config import canonical, recommended, workflow_id
from chemworkflow.registry import Registry, UNKNOWN, checked_import


class RegistryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "registry.sqlite3"
        self.registry = Registry(self.path)

    def test_recommended_identity_and_caffeine(self):
        identifier = "3b8c78ff524b641682b7ae318d012caf55efaf4eebbdda2ed837706d03bff195"
        self.assertEqual(workflow_id(recommended()), identifier)
        self.assertEqual(
            self.registry.retrieve("CW-3B8C78FF")["workflow_id"], identifier
        )
        self.assertEqual(
            rdMolDescriptors.CalcNumHBA(
                Chem.MolFromSmiles("Cn1c(=O)c2c(ncn2C)n(C)c1=O")
            ),
            3,
        )

    def test_deduplication_restart_and_names(self):
        cfg = recommended()
        cfg["cap"] = 4
        registered = self.registry.register(cfg, "Review A")
        reopened = Registry(self.path)
        for key in ("short_id", "workflow_id"):
            result = reopened.retrieve(registered[key])
            self.assertEqual(result["config"], cfg)
            self.assertTrue(result["compatible"])
            self.assertEqual(result["registered"], registered["registered"])
        self.assertEqual(reopened.register(cfg)["name"], "Review A")
        self.assertEqual(
            reopened.register(cfg, "Review B")["workflow_id"], registered["workflow_id"]
        )
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM workflows").fetchone()[0], 2
            )

    def test_unknown_ambiguous_and_corrupt(self):
        with self.assertRaisesRegex(ValueError, "Workflow not found"):
            self.registry.retrieve("CW-DEADBEEF")
        r = self.registry.register(recommended())
        with closing(sqlite3.connect(self.path)) as db, db:
            # Inject a second short-ID mapping solely to exercise collision handling.
            db.execute(
                "INSERT INTO workflows VALUES(?,?,?,?,?)",
                ("0" * 64, r["short_id"], "{}", "", "test"),
            )
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.registry.retrieve(r["short_id"])
        self.assertEqual(
            self.registry.retrieve(r["workflow_id"])["config"], recommended()
        )
        with self.assertRaisesRegex(ValueError, "integrity"):
            self.registry.retrieve("0" * 64)

    def test_import_validation(self):
        cfg = recommended()
        env = dict(configuration=cfg, workflow_id=workflow_id(cfg))
        self.assertEqual(checked_import(env), (cfg, ""))
        for invalid in (
            {**env, "workflow_id": "0" * 64},
            {"configuration": cfg},
            [],
            {**cfg, "cap": -1},
        ):
            with self.assertRaises(ValueError):
                checked_import(invalid)
        cfg["versions"]["rdkit"] = "different"
        with self.assertRaisesRegex(ValueError, "Incompatible"):
            checked_import(env)
