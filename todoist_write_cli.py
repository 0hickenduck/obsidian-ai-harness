"""Write-capable Todoist CLI wrapper for projector/executor agents."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import todoist_agent_cli as core  # noqa: E402


def usage():
    print(
        "Usage: python todoist_write_cli.py "
        "[schema | close <task_id> | dry_run <json_file> | bulk_add <json_file> | "
        "dry_run_update <json_file> | bulk_update <json_file> | "
        "dry_run_close <json_file> | bulk_close <json_file> | smoke_test [project_name]]"
    )


if __name__ == "__main__":
    if len(sys.argv) < 2:
        usage()
        sys.exit(1)

    command = sys.argv[1]
    if command == "schema":
        core.schema()
    elif command == "close" and len(sys.argv) == 3:
        if not core.close_task(sys.argv[2]):
            sys.exit(1)
    elif command == "dry_run" and len(sys.argv) == 3:
        core.dry_run(sys.argv[2])
    elif command == "bulk_add" and len(sys.argv) == 3:
        core.bulk_add(sys.argv[2])
    elif command == "dry_run_update" and len(sys.argv) == 3:
        core.dry_run_update(sys.argv[2])
    elif command == "bulk_update" and len(sys.argv) == 3:
        core.bulk_update(sys.argv[2])
    elif command == "dry_run_close" and len(sys.argv) == 3:
        core.dry_run_close(sys.argv[2])
    elif command == "bulk_close" and len(sys.argv) == 3:
        core.bulk_close(sys.argv[2])
    elif command == "smoke_test":
        project_name = sys.argv[2] if len(sys.argv) == 3 else "Career"
        try:
            core.todoist_smoke_test(project_name)
        except Exception as exc:
            print(f"Todoist smoke test failed: {exc}")
            sys.exit(1)
    else:
        usage()
        sys.exit(1)
