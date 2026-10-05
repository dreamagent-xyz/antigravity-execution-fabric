import argparse
import json
import sqlite3

from server.config import Settings


def main():
    parser = argparse.ArgumentParser(description="Read-only fabric diagnostics")
    parser.add_argument("operation", choices=["workers", "tasks", "health", "artifacts"])
    parser.add_argument("task_id", nargs="?")
    args = parser.parse_args()
    path = Settings.from_env().root / "fabric.sqlite3"
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as database:
        if args.operation == "health":
            result = {"database": database.execute("PRAGMA quick_check").fetchone()[0]}
        elif args.operation == "artifacts":
            result = [json.loads(row[0]) for row in database.execute(
                "SELECT data FROM artifacts WHERE task_id=?", (args.task_id,))]
            result = [{key: value for key, value in item.items() if key != "blob"} for item in result]
        else:
            table = "workers" if args.operation == "workers" else "tasks"
            result = [json.loads(row[0]) for row in database.execute(f"SELECT data FROM {table}")]
            if args.operation == "tasks":
                result = [{key: value for key, value in item.items() if key not in
                           ("instruction", "seed_artifacts", "process_identity")} for item in result]
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
