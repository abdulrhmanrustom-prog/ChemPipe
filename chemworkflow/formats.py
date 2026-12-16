import csv
import json
import re
from pathlib import Path
from rdkit import Chem

csv.field_size_limit(2**31 - 1)


def write_sdf(writer, result, row, metadata_tag, mol=None):
    if mol is None:
        mol = Chem.MolFromSmiles(result["standardized_smiles"])
    mol.SetProp("_Name", result["source_id"].split("\n")[0].replace("\r", " "))
    for name, value in row.items():
        value = str(value)
        if (
            not name.startswith("_")
            and not any(ch in name for ch in "<>\r\n")
            and not any(ch in value for ch in "\r\n")
            and value != "$$$$"
        ):
            mol.SetProp(name, value)
    # One lossless property also covers multiline fields and reserved SD tags.
    mol.SetProp(
        metadata_tag, json.dumps(row, ensure_ascii=False, separators=(",", ":"))
    )
    writer.write(mol)


def records(path):
    path = Path(path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        ext = path.suffix.lower()
        if ext == ".csv":
            reader = csv.DictReader(stream, strict=True)
            names = reader.fieldnames
            if not names or any(not x for x in names) or len(set(names)) != len(names):
                raise ValueError("CSV needs unique nonempty column names")
            for row in reader:
                if None in row or None in row.values():
                    raise ValueError(
                        f"CSV column count mismatch near line {reader.line_num}"
                    )
                yield row
        elif ext in (".smi", ".smiles", ".txt"):
            for line in stream:
                fields = line.rstrip().split(None, 1)
                yield {
                    "smiles": fields[0] if fields else "",
                    "compound_id": fields[1] if len(fields) > 1 else "",
                }
        elif ext == ".sdf":
            lines = []
            for line in stream:
                if line.rstrip("\r\n") == "$$$$":
                    yield sdf_row(lines)
                    lines = []
                else:
                    lines.append(line)
            if lines:
                yield sdf_row(lines)
        else:
            raise ValueError("Choose CSV, SDF or SMILES text")


def sdf_row(lines):
    raw = "".join(lines).replace("\r\n", "\n")
    mol, sep, props = raw.partition("M  END")
    row = {
        "molblock": mol + sep + "\n",
        "compound_id": lines[0].strip() if lines else "",
        "source_sdf_record": raw,
    }
    for match in re.finditer(
        r"(?m)^>[^\n]*?<([^>]+)>[^\n]*\n(.*?)(?=\n\n|\Z)", props, re.S
    ):
        key = match[1]
        while key in row:
            key = "SDF_" + key
        row[key] = match[2].rstrip("\n")
    return row


def inspect_file(path):
    columns = {}
    preview = []
    count = 0
    for count, row in enumerate(records(path), 1):
        columns.update(dict.fromkeys(row))
        if count <= 5:
            preview.append(row)
    if not count:
        raise ValueError("Database contains no records")
    return dict(columns=list(columns), preview=preview, count=count)
