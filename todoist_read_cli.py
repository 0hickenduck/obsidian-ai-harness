"""Read-only Todoist CLI wrapper for source-adapter agents."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import todoist_agent_cli as core  # noqa: E402


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def coverage(command, scope, result_count=None):
    return {
        "system": "todoist",
        "command": f"python .agents/scripts/todoist_read_cli.py {command}",
        "checked_at": now_iso(),
        "scope": scope,
        "result_count": result_count,
        "pagination_complete": True,
        "body_completeness": "not_applicable",
    }


def emit_ok(command, scope, data_key, data):
    print(
        json.dumps(
            {
                "ok": True,
                data_key: data,
                "coverage": coverage(command, scope, len(data) if isinstance(data, list) else 1),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def emit_blocked(command, scope, exc):
    print(
        json.dumps(
            {
                "ok": False,
                "blocked": True,
                "not_done": [
                    {
                        "system": "todoist",
                        "reason": str(exc),
                    }
                ],
                "coverage": coverage(command, scope, None),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def schema():
    sample = {
        "purpose": "Read-only Todoist source adapter. This CLI must not create, update, close, move, or delete tasks.",
        "commands": {
            "projects": "List Todoist projects.",
            "fetch": "Fetch active AI-managed tasks only.",
            "fetch_all": "Fetch all active tasks for reconciliation and parent/subtask audits.",
            "get <task_id>": "Fetch one active task by ID.",
        },
        "result_fields": [
            "id",
            "content",
            "description",
            "labels",
            "is_agent_task",
            "project_id",
            "section_id",
            "parent_id",
            "priority",
            "due",
            "deadline",
            "url",
        ],
        "output_shape": {
            "ok": True,
            "tasks_or_projects_or_task": [],
            "coverage": {
                "system": "todoist",
                "command": "python .agents/scripts/todoist_read_cli.py fetch",
                "checked_at": "UTC ISO timestamp",
                "scope": {},
                "result_count": 0,
                "pagination_complete": True,
                "body_completeness": "not_applicable",
            },
        },
    }
    print(json.dumps(sample, ensure_ascii=False, indent=2))


def usage():
    print("Usage: python todoist_read_cli.py [schema | projects | fetch | fetch_all | get <task_id>]")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        usage()
        sys.exit(1)

    command = sys.argv[1]
    try:
        if command == "schema":
            schema()
        elif command == "projects":
            emit_ok("projects", {"resource": "projects"}, "projects", core.project_summaries())
        elif command == "fetch":
            emit_ok(
                "fetch",
                {"resource": "tasks", "include_all": False, "ai_managed_only": True},
                "tasks",
                core.collect_tasks(include_all=False),
            )
        elif command == "fetch_all":
            emit_ok(
                "fetch_all",
                {"resource": "tasks", "include_all": True, "ai_managed_only": False},
                "tasks",
                core.collect_tasks(include_all=True),
            )
        elif command == "get" and len(sys.argv) == 3:
            emit_ok(
                f"get {sys.argv[2]}",
                {"resource": "task", "task_id": sys.argv[2]},
                "task",
                core.fetch_task_by_id(sys.argv[2]),
            )
        else:
            usage()
            sys.exit(1)
    except Exception as exc:
        emit_blocked(command, {"resource": "todoist"}, exc)
        sys.exit(1)
