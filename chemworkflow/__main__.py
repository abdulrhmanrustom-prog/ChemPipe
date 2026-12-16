import argparse
import json
from pathlib import Path
from .engine import run
from .server import serve
from .registry import Registry, checked_import


def main():
    ap = argparse.ArgumentParser(
        description="ChemPipe local chemical database preparation"
    )
    sub = ap.add_subparsers(dest="action")
    gui = sub.add_parser("gui")
    gui.add_argument("--port", type=int, default=0)
    gui.add_argument("--no-browser", action="store_true")
    cli = sub.add_parser("run")
    cli.add_argument("input", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--smiles", default=None)
    cli.add_argument("--id", default="")
    cli.add_argument("--config", type=Path)
    cli.add_argument("--chunk", type=int, default=256)
    cli.add_argument("--sdf", action="store_true")
    args = ap.parse_args()
    if args.action == "run":
        try:
            registry = Registry()
            config = None
            if args.config:
                config, notice = checked_import(
                    json.loads(args.config.read_text(encoding="utf-8-sig"))
                )
                registry.register(config)
                if notice:
                    print(notice)
            result = run(
                args.input,
                args.output,
                args.smiles
                or ("molblock" if args.input.suffix.lower() == ".sdf" else "smiles"),
                args.id,
                config,
                args.chunk,
                sdf=args.sdf,
            )
            registry.register(result["configuration"])
            print(
                f"Retained {result['run']['retained']} of {result['run']['records']} | {result['workflow_id']}"
            )
        except (ValueError, OSError, RuntimeError) as exc:
            ap.exit(1, f"Run failed: {exc}\n")
    else:
        serve(getattr(args, "port", 0), not getattr(args, "no_browser", False))


if __name__ == "__main__":
    main()
