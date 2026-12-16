import csv
import json
import tempfile
import sqlite3
import unittest
from pathlib import Path
from collections import Counter
from chemworkflow.config import *
from chemworkflow.engine import run, Cancelled
from chemworkflow.structures import parse, prepare, identities, connectivity
from chemworkflow.profiling import failures
from chemworkflow.selection import select
from chemworkflow.formats import records
from rdkit import Chem
from chembl_structure_pipeline import standardizer as S

ROOT = Path(__file__).resolve().parents[1]
# The 53 hand-selected and synthetic test records were shuffled with seed 20261209.
EXAMPLES = ROOT / "tests" / "fixtures"


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class ChemicalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.dest = Path(cls.temp.name) / "out"
        cls.manifest = run(
            EXAMPLES / "chemical_fixture.csv",
            cls.dest,
            identifier="compound_id",
            sdf=True,
        )
        cls.report = read(cls.dest / "Processing_Report.csv")
        cls.byid = {r["compound_id"]: r for r in cls.report}
        cls.fields = cls.manifest["run"]["fields"]

    def value(self, id, field):
        return self.byid[id][self.fields[field]]

    def test_traceability(self):
        source = read(EXAMPLES / "chemical_fixture.csv")
        self.assertEqual(len(self.report), 53)
        for i, (r, s) in enumerate(zip(self.report, source, strict=True), 1):
            self.assertEqual({k: r[k] for k in s}, s)
            self.assertEqual(r[self.fields["record_key"]], str(i))
        stages = self.manifest["run"]["stages"]
        left = 53
        for s in STAGES:
            self.assertEqual(stages[s]["entering"], left)
            left -= stages[s]["excluded"]
            self.assertEqual(stages[s]["remaining"], left)
        clean = read(self.dest / "Cleaned_Database.csv")
        self.assertEqual(left, len(clean))
        self.assertEqual(len(list(records(self.dest / "Cleaned_Database.sdf"))), left)
        for row in clean:
            self.assertTrue(
                all(row[self.fields[k]] == "pass" for k in ("Lipinski", "Veber"))
            )

    def test_invalid(self):
        for n in range(46, 51):
            key = f"{n:03}"
            self.assertEqual(self.value(key, "stage"), "validation")
            self.assertEqual(self.value(key, "Lipinski"), "not evaluated")
        self.assertIn("valence", self.value("050", "reason").lower())
        self.assertIn("multicomponent", self.value("019", "reason"))
        self.assertIn("Unsupported", self.value("045", "reason"))
        for key in ("037", "038"):
            self.assertEqual(self.value(key, "stage"), "Lipinski")

    def test_identity(self):
        for group in (
            ("001", "002", "003"),
            ("020", "021"),
            ("013", "014"),
            ("015", "016"),
            ("017", "018"),
        ):
            self.assertEqual(
                len({self.value(i, "standardized_smiles") for i in group}), 1
            )
            self.assertEqual(self.value(group[-1], "stage"), "duplicates")
        for group in (
            ("004", "005", "006"),
            ("008", "009", "010"),
            ("001", "011", "012"),
        ):
            self.assertEqual(
                len({self.value(i, "standardized_smiles") for i in group}), 3
            )
        for key, status in {
            "004": "specified",
            "005": "specified",
            "006": "unspecified",
            "007": "partially specified",
            "008": "specified",
            "009": "specified",
            "010": "unspecified",
        }.items():
            self.assertEqual(self.value(key, "stereo_status"), status)
        self.assertEqual(self.value("043", "formal_charge"), "1")
        self.assertEqual(self.value("044", "standardized_smiles"), "NCC(=O)O")

    def test_chEMBL_deviation(self):
        m = parse("[13CH3]CO")
        self.assertNotIn("13", Chem.MolToSmiles(S.get_parent_mol(m)[0]))
        self.assertIn("13", Chem.MolToSmiles(prepare(m, recommended())))
        for s in ("C/C=C/C", "C/C=C\\C", "O=C(O)[C@H](O)[C@H](O)C(=O)O"):
            m = parse(s)
            self.assertEqual(
                Chem.MolToSmiles(m), Chem.MolToSmiles(prepare(m, recommended()))
            )
        self.assertEqual(connectivity(parse("[2H]OCC")), connectivity(parse("CCO")))

    def test_descriptors_and_alerts(self):
        # External reference identities: PubChem CID 702 and CID 241.
        self.assertEqual(self.value("001", "inchikey"), "LFQSCWFLJHTTHZ-UHFFFAOYSA-N")
        self.assertEqual(self.value("020", "inchikey"), "UHOVQNZJYSORNB-UHFFFAOYSA-N")
        self.assertAlmostEqual(float(self.value("001", "MW")), 46.07, delta=0.02)
        for key, values in {
            "001": dict(heavy_atoms=3, carbons=2, HBA=1, HBD=1, total_atoms=9),
            "020": dict(heavy_atoms=6, carbons=6, rings=1, HBA=0, HBD=0),
        }.items():
            for name, v in values.items():
                self.assertEqual(int(self.value(key, name)), v)
        self.assertIn("catechol_A", self.value("040", "PAINS_matches"))
        self.assertIn("catechol", self.value("040", "BRENK_matches"))
        stats = self.manifest["run"]["alert_summary"]
        self.assertEqual(
            stats["union"], stats["PAINS"] + stats["BRENK"] - stats["overlap"]
        )
        self.assertEqual(self.manifest["run"]["stages"]["alerts"]["excluded"], 0)

    def test_boundaries(self):
        for name, limits in LIMITS.items():
            for k, (lo, hi) in limits.items():
                for limit, delta in ((lo, -0.001), (hi, 0.001)):
                    if limit is not None:
                        self.assertFalse(failures({k: limit}, {k: [lo, hi]}))
                        self.assertEqual(
                            failures({k: limit + delta}, {k: [lo, hi]}), [k]
                        )

    def test_cap_and_order(self):
        clean = read(self.dest / "Cleaned_Database.csv")
        seen = Counter(r[self.fields["scaffold"]] for r in clean)
        self.assertGreater(seen.pop(""), 3)
        self.assertLessEqual(max(seen.values()), 3)
        for s in ("030", "031", "032", "033", "034"):
            self.assertEqual(self.value(s, "status"), "retained")
        for core in seen:
            candidates = [r for r in self.report if r[self.fields["scaffold"]] == core]
            ordered = sorted(
                candidates,
                key=lambda r: (
                    -int(r[self.fields["score"]]),
                    r[self.fields["standardized_smiles"]],
                    r["compound_id"],
                ),
            )
            self.assertEqual(
                [r for r in ordered if r[self.fields["status"]] == "retained"],
                ordered[:3],
            )
        wanted = sorted(r[self.fields["standardized_smiles"]] for r in clean)
        for name, chunk in (("chemical_fixture", 7), ("chemical_fixture_shuffled", 1)):
            dest = Path(self.temp.name) / name
            res = run(
                EXAMPLES / (name + ".csv"),
                dest,
                identifier="compound_id",
                configuration=self.manifest,
                chunk=chunk,
            )
            self.assertEqual(res["workflow_id"], self.manifest["workflow_id"])
            self.assertNotEqual(res["run"]["run_id"], self.manifest["run"]["run_id"])
            self.assertEqual(
                sorted(
                    r[self.fields["standardized_smiles"]]
                    for r in read(dest / "Cleaned_Database.csv")
                ),
                wanted,
            )

    def test_formats(self):
        identities = []
        for ext, col in (("sdf", "molblock"), ("smi", "smiles")):
            dst = Path(self.temp.name) / ext
            r = run(EXAMPLES / ("format_fixture." + ext), dst, col, "compound_id")
            self.assertEqual(r["run"]["records"], 10)
            identities.append(
                [
                    row[self.fields["standardized_smiles"]]
                    for row in read(dst / "Cleaned_Database.csv")
                ]
            )
        self.assertEqual(*identities)

    def test_configuration(self):
        c = recommended()
        original = workflow_id(c)
        c["rules"]["Lipinski"]["limits"]["MW"][1] = 500.0
        self.assertEqual(workflow_id(c), original)
        c["cap"] = 2
        self.assertNotEqual(workflow_id(c), original)
        c["cap"] = -1
        with self.assertRaises(ValueError):
            validate(c)
        c = recommended()
        c["standardize"] = False
        with self.assertRaises(ValueError):
            validate(c)

    def test_custom_alert_exclusion(self):
        c = recommended()
        c["alerts"]["PAINS"] = "exclude"
        c["identity"] = "disabled"
        c["cap"] = 0
        for r in c["rules"].values():
            r["mode"] = "disabled"
        dst = Path(self.temp.name) / "custom"
        run(EXAMPLES / "chemical_fixture.csv", dst, configuration=c)
        rows = {r["compound_id"]: r for r in read(dst / "Processing_Report.csv")}
        self.assertEqual(rows["040"][self.fields["stage"]], "alerts")
        self.assertEqual(rows["002"][self.fields["score_max"]], "0")
        self.assertEqual(rows["002"][self.fields["status"]], "retained")

    def test_cancel(self):
        dst = Path(self.temp.name) / "cancelled"
        with self.assertRaises(Cancelled):
            run(EXAMPLES / "chemical_fixture.csv", dst, cancelled=lambda: True)
        self.assertFalse(dst.exists())

    def test_rank_priority_in_isolation(self):
        with sqlite3.connect(":memory:") as db:
            db.execute(
                "CREATE TABLE rows(i INTEGER PRIMARY KEY,core,score,identity,id,source,result)"
            )
            for key, score in [
                ("f", 2),
                ("c", 2),
                ("a", 1),
                ("e", 3),
                ("d", 0),
                ("b", 3),
            ]:
                db.execute(
                    "INSERT INTO rows(core,score,identity,id,source,result) VALUES('ring',?,?,'','','{}')",
                    (score, key),
                )
            select(
                db, 3, lambda *args: None, lambda row, *args: row.update(excluded=True)
            )
            keys = [
                r[0]
                for r in db.execute(
                    "SELECT identity FROM rows WHERE result='{}' ORDER BY score DESC,identity"
                )
            ]
            self.assertEqual(keys, ["b", "e", "c"])

    def test_refuse_existing_output_and_invalid_files(self):
        with self.assertRaises(FileExistsError):
            run(EXAMPLES / "chemical_fixture.csv", self.dest)
        bad = Path(self.temp.name) / "broken.csv"
        bad.write_text("id,smiles\n001,CCO,extra\n")
        dest = Path(self.temp.name) / "broken-output"
        with self.assertRaisesRegex(ValueError, "column count"):
            run(bad, dest)
        self.assertFalse(dest.exists())
        with self.assertRaisesRegex(ValueError, "field is absent"):
            run(EXAMPLES / "chemical_fixture.csv", dest, smiles="nonexistent")
        self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()
