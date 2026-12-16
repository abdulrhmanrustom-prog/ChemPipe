import csv
import json
import tempfile
import unittest
from pathlib import Path
from rdkit import Chem
from chemworkflow.structures import parse, prepare, verify_stereo, Unsupported
from chemworkflow.config import recommended, import_config, workflow_id, LIMITS
from chemworkflow.profiling import scaffold
from chemworkflow.engine import run

# Source and expected product drawings specified separately. Compare labelled
# molecular graphs using canonical isomeric serialization, independent of input order.
PARENTS = [
    ("F[C@H](Cl)Br", "Br[C@@H](Cl)F"),
    ("F[C@@H](Cl)Br", "Br[C@H](Cl)F"),
    ("C[C@H](O)[C@H](F)Cl", "Cl[C@@H](F)[C@@H](O)C"),
    ("C[C@H](O)[C@@H](F)Cl", "Cl[C@H](F)[C@@H](O)C"),
    ("C[C@H](O)C(F)Cl", "ClC(F)[C@@H](O)C"),
    ("CC(O)C(F)Cl", "ClC(F)C(O)C"),
    ("F/C=C/Cl", "Cl/C=C/F"),
    ("F/C=C\\Cl", "Cl/C=C\\F"),
    ("[13CH3][C@H](O)F", "F[C@@H](O)[13CH3]"),
    ("C[C@H](O)CS(C)=O", "C[C@H](O)C[S+](C)[O-]"),
    ("[Na+].CC(C)Cc1ccc([C@@H](C)C(=O)[O-])cc1", "CC(C)Cc1ccc([C@@H](C)C(=O)O)cc1"),
    ("[K+].CC(=O)[O-]", "CC(=O)O"),
    (
        "C[NH2+]CC[C@H](Oc1cccc2ccccc12)c1cccs1.[Cl-]",
        "CNCC[C@H](Oc1cccc2ccccc12)c1cccs1",
    ),
    (
        "C[NH2+]CC[C@H](Oc1cccc2ccccc12)c1cccs1.CS(=O)(=O)[O-]",
        "CNCC[C@H](Oc1cccc2ccccc12)c1cccs1",
    ),
    ("CC(=O)Nc1ccc(O)cc1.O", "CC(=O)Nc1ccc(O)cc1"),
    ("CC(=O)Nc1ccc(O)cc1.CCO", "CC(=O)Nc1ccc(O)cc1"),
    ("[NH3+]CC(=O)[O-]", "NCC(=O)O"),
    ("C[N+](C)(C)C.[Cl-]", "C[N+](C)(C)C"),
]


class Preservation(unittest.TestCase):
    def test_parent_panel(self):
        for raw, expected in PARENTS:
            with self.subTest(raw=raw):
                m = prepare(parse(raw), recommended())
                self.assertEqual(
                    Chem.MolToSmiles(m), Chem.MolToSmiles(Chem.MolFromSmiles(expected))
                )

    def test_same_count_inversion_and_relocation(self):
        for src, dst in [
            ("C[C@H](O)[C@H](F)Cl", "C[C@@H](O)[C@H](F)Cl"),
            ("C[C@H](O)C(F)Cl", "CC(O)[C@H](F)Cl"),
            ("F/C=C/Cl", "F/C=C\\Cl"),
        ]:
            with self.assertRaisesRegex(Unsupported, "Site-specific"):
                verify_stereo(parse(src), parse(dst))
        m = prepare(parse("C[C@H](O)CS(C)=O"), recommended())
        self.assertIn("unverified", m.GetProp("_CW_stereo_warning"))

    def test_isotope_scope_and_output(self):
        source = ["c1ccccc1", "[13cH]1ccccc1", "[2H]c1ccccc1"]
        for typ in ("typed", "generic"):
            self.assertEqual(len({scaffold(parse(s), typ) for s in source}), 1)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "example.csv"
            path.write_text(
                "smiles,CW_standardized_smiles\n"
                + "".join(s + ",original\n" for s in source)
            )
            result = run(path, root / "out", sdf=True)
            field = result["run"]["fields"]["standardized_smiles"]
            self.assertNotEqual(field, "CW_standardized_smiles")
            with (root / "out" / "Cleaned_Database.csv").open(newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual({r["CW_standardized_smiles"] for r in rows}, {"original"})
            self.assertEqual(len({r[field] for r in rows}), 3)
            self.assertEqual(
                {
                    Chem.MolToSmiles(m)
                    for m in Chem.SDMolSupplier(
                        str(root / "out" / "Cleaned_Database.sdf"), removeHs=True
                    )
                },
                {r[field] for r in rows},
            )
            for row in rows:
                self.assertEqual(
                    int(row["CW_score"]),
                    sum(
                        row["CW_" + rule] == "pass"
                        for rule in ("Ghose", "Egan", "Muegge")
                    ),
                )

    def test_legacy_migration(self):
        c = recommended()
        c["schema"] = 1
        c["versions"]["engine"] = "0.1.0"
        for key in ("scaffold_isotopes", "stereo_check"):
            del c["methods"][key]
        c["cap"] = 2
        migrated, notice = import_config(c)
        self.assertTrue(notice)
        self.assertEqual(migrated["cap"], 2)
        self.assertNotEqual(workflow_id(migrated), workflow_id(recommended()))
