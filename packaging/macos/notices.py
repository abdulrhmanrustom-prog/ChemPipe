"""Preserve conda notices outside the packed environment, including native libraries."""
import json
from pathlib import Path
import shutil
import sys

output = Path(sys.argv[1])
output.mkdir()
rows = []
for meta in sorted((Path(sys.prefix) / "conda-meta").glob("*.json")):
    item = json.loads(meta.read_bytes())
    info = Path(item["link"]["source"]) / "info"
    if not info.is_dir():
        raise RuntimeError(f"Missing package cache for {meta.name}")
    dest = output / meta.stem
    for entry in info.iterdir():
        if entry.name.lower().startswith(("license", "copying", "notice")):
            dest.mkdir(exist_ok=True)
            if entry.is_dir():
                shutil.copytree(entry, dest / entry.name)
            else:
                shutil.copyfile(entry, dest / entry.name)
    recipe = info / "recipe"
    for filename in ("meta.yaml", "recipe.yaml"):
        if (recipe / filename).is_file():
            dest.mkdir(exist_ok=True)
            shutil.copyfile(recipe / filename, dest / filename)
            break
    rows.append({k: item.get(k) for k in ("name", "version", "build", "license", "url", "sha256")})
    print(meta.stem, item.get("license"), "notices", (dest / "licenses").exists())
assert rows
(output / "packages.json").write_text(json.dumps(rows, indent=2))
