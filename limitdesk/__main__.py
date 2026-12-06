"""LimitDesk command-line entry point."""
import argparse
import json
from pathlib import Path

from .contracts import Dates, InputError
from .demo import read_folder, seed
from .engine import calculate
from .store import Conflict, NotFound, Store


def parser():
    root = argparse.ArgumentParser(prog="python -m limitdesk", description=__doc__)
    root.add_argument("--db", type=Path, default=Path(".local/limitdesk.sqlite"))
    actions = root.add_subparsers(dest="action", required=True)
    for name in ("calculate", "publish"):
        command = actions.add_parser(name)
        command.add_argument("directory", type=Path)
        command.add_argument("--prior", required=True)
        command.add_argument("--as-of", required=True)
    command = actions.add_parser("correct")
    command.add_argument("run")
    command.add_argument("directory", type=Path)
    command.add_argument("--note", required=True)
    command = actions.add_parser("inspect")
    command.add_argument("run")
    command = actions.add_parser("review")
    command.add_argument("run")
    command.add_argument("version", type=int)
    command.add_argument("decision", choices=("acknowledged", "returned"))
    command.add_argument("--note", required=True)
    command = actions.add_parser("export")
    command.add_argument("run")
    command.add_argument("format", choices=("pdf", "xlsx", "csv"))
    command.add_argument("output", type=Path)
    actions.add_parser("seed")
    return root


def main():
    options = parser()
    args = options.parse_args()
    try:
        if args.action == "calculate":
            result = calculate(read_folder(args.directory), Dates.parse(args.prior, args.as_of))
        else:
            result = operate(Store(args.db), args)
    except (InputError, Conflict, NotFound, OSError) as exc:
        options.exit(2, f"limitdesk: {exc}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))


def operate(store, args):
    if args.action == "seed":
        return seed(store)
    if args.action == "publish":
        run, created = store.publish(read_folder(args.directory), Dates.parse(args.prior, args.as_of))
        return {"id": run, "created": created}
    if args.action == "correct":
        run, created = store.publish(read_folder(args.directory), None, args.run, args.note)
        return {"id": run, "created": created}
    if args.action == "review":
        return store.review(args.run, args.version, args.decision, args.note)
    if args.action == "export":
        from .exports import export

        data, _, _ = export(store.get(args.run), args.format)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(data)
        return {"path": str(args.output), "bytes": len(data)}
    return store.get(args.run)


if __name__ == "__main__":
    main()
