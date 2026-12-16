"""Check the recommended workflow and parent selection."""
import json
from pathlib import Path
import unittest

from rdkit import Chem
from chemworkflow import __version__
from chemworkflow.config import recommended, workflow_id
from chemworkflow.structures import parse, prepare, Unsupported


class ResearchEngineTests(unittest.TestCase):
    def test_research_preset(self):
        preset = json.loads((Path(__file__).resolve().parents[1] / "Recommended.json").read_bytes())
        self.assertEqual(__version__, "0.1.4")
        self.assertEqual(preset, recommended())
        self.assertEqual(workflow_id(preset), "3b8c78ff524b641682b7ae318d012caf55efaf4eebbdda2ed837706d03bff195")
        self.assertEqual(preset["cap"], 3)

    def test_choline_parent(self):
        parent = prepare(parse("C[N+](C)(C)CCO.[Cl-]"), recommended())
        self.assertEqual(Chem.MolToSmiles(parent), "C[N+](C)(C)CCO")

    def test_charge_balance(self):
        for value in ("C[N+](C)(C)CCO.[Na+]", "C[N+](C)(C)CC[N+](C)(C)C.[Cl-]"):
            with self.subTest(value=value), self.assertRaisesRegex(Unsupported, "stoichiometry"):
                prepare(parse(value), recommended())
