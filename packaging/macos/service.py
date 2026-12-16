"""Entry point for the bundled runtime and the installed-bundle verification."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chemworkflow.__main__ import main

if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.argv.extend(["gui", "--no-browser"])
    main()
