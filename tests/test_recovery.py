"""One public PubChem example and controlled recovery failures."""
import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from rdkit import Chem
from chemworkflow import engine
from chemworkflow.config import recommended
from chemworkflow.structures import parse, prepare, recover_parent, Unsupported


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "input.csv"
        with Path(__file__).with_name("pubchem_44358527.csv").open() as f:
            self.smiles = next(csv.DictReader(f))["smiles"]
        with self.file.open("w", newline="") as f:
            csv.writer(f).writerows([["compound_id", "smiles"],
                                     ["44358527", self.smiles], ["ok", "CCO"]])

    def process(self, config=None):
        out = self.root / "out"
        engine.run(self.file, out, identifier="compound_id", configuration=config, sdf=True)
        with (out / "Processing_Report.csv").open(encoding="utf8") as f:
            affected, control = csv.DictReader(f)
        self.assertEqual(control["CW_status"], "retained")
        return affected

    def test_real_pubchem_recovery(self):
        m = prepare(parse(self.smiles), recommended())
        key = Chem.MolToSmiles(m)
        needs_recovery = Chem.MolFromSmiles(key) is None
        row = self.process()
        self.assertEqual(row["CW_standardized_smiles"], key)
        self.assertAlmostEqual(float(row["CW_MW"]), engine.descriptors(m)["MW"])
        self.assertEqual(row["CW_inchikey"], "ZJAXWUGBCZKPBE-UHFFFAOYSA-N")
        self.assertAlmostEqual(float(row["CW_MW"]), 1295.369)
        self.assertEqual("Identity-checked Kekule recovery" in row["CW_warnings"], needs_recovery)
        print("CID 44358527 native fallback required:", needs_recovery)
        self.assertEqual(row["CW_stage"], "Lipinski")

    def force_descriptor_retry(self):
        # RDKit builds differ on native aromatic reparse of the fullerene.
        # Fail only the first parse of that exact key, never input or retry.
        key = Chem.MolToSmiles(prepare(parse(self.smiles), recommended()))
        parse_smiles = Chem.MolFromSmiles
        pending = True

        def simulate(value, *args, **kwargs):
            nonlocal pending
            if pending and value == key and not args and not kwargs:
                pending = False
                return None
            return parse_smiles(value, *args, **kwargs)

        return patch.object(Chem, "MolFromSmiles", side_effect=simulate)

    def test_recovered_sdf(self):
        cfg = recommended()
        for rule in cfg["rules"].values():
            rule["mode"] = "disabled"
        with self.force_descriptor_retry():
            row = self.process(cfg)
        self.assertIn("Identity-checked Kekule recovery", row["CW_warnings"])
        self.assertEqual(row["CW_status"], "retained")
        with Chem.SDMolSupplier(str(self.root / "out" / "Cleaned_Database.sdf")) as sd:
            self.assertEqual(len(sd), 2)
            self.assertEqual(Chem.MolToSmiles(sd[0]), row["CW_standardized_smiles"])

    def test_recovery_failure_is_local(self):
        with self.force_descriptor_retry(), patch.object(engine, "recover_parent", side_effect=Unsupported("mismatch")):
            row = self.process()
        self.assertEqual(row["CW_status"], "excluded")
        self.assertEqual(row["CW_stage"], "descriptors")
        self.assertIn("Kekule recovery failed: mismatch", row["CW_reason"])
        self.assertEqual(row["CW_MW"], "not evaluated")

    def test_preservation_and_rejection(self):
        for s, other in [
            ("F[C@H](Cl)Br", "F[C@@H](Cl)Br"),
            ("F/C=C/F", "F/C=C\\F"),
            ("[13CH3]CO", "C[13CH2]O"),
            ("C[NH3+]", "CN"),
            ("CCO", "COC"),
        ]:
            with self.subTest(s=s):
                m, different = parse(s), parse(other)
                key = Chem.MolToSmiles(m)
                self.assertEqual(Chem.MolToSmiles(recover_parent(m, key)), key)
                for bad in (None, different):
                    with patch.object(Chem, "MolFromSmiles", return_value=bad):
                        with self.assertRaises(Unsupported):
                            recover_parent(m, key)
                with self.assertRaises(Unsupported):
                    recover_parent(different, key)
