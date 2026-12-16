"""Compare the mounted macOS app output against the Windows reference output."""
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
FLOATS = {"CW_MW", "CW_LogP", "CW_TPSA", "CW_MR", "CW_Fsp3"}
result = Path(sys.argv[1])
expected = json.loads((ROOT / "tests/chemical-regression.json").read_text())
actual = json.loads((result / "Workflow.json").read_text())
assert actual["workflow_id"] == expected["workflow_id"]
assert actual["run"]["retained"] == 31 and actual["run"]["records"] == 53
with ZipFile(ROOT / "tests/windows-fixture-reference.zip") as archive:
    for name, digest in expected["byte_identical"].items():
        original = archive.read(name)
        assert hashlib.sha256(original).hexdigest() == digest
        windows = original.decode("utf-8-sig").replace("\r\n", "\n")
        mac = (result / name).read_text(encoding="utf-8-sig")
        if name.endswith(".csv"):
            left, right = [list(csv.DictReader(io.StringIO(s))) for s in (windows, mac)]
            assert len(left) == len(right)
            for a, b in zip(left, right):
                assert list(a) == list(b)
                for field, value in a.items():
                    if value == b[field]:
                        continue
                    if field in FLOATS and value and b[field]:
                        assert math.isclose(float(value), float(b[field]), abs_tol=1e-10, rel_tol=1e-12), (name,field,value,b[field])
                    else:
                        assert value == b[field], (name,field,value,b[field])
        else:
            # The SDF carries the molblocks and retained-row JSON properties.
            assert windows == mac, "SDF differs after newline normalization"
        print(name, "PASS", "exact text" if windows == mac else "within descriptor tolerance")
print("53 inputs; 31 retained; Workflow ID", actual["workflow_id"])
