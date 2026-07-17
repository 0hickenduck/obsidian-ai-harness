import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE_URL = "https://api.todoist.com/api/v1"
DEFAULT_TOKEN_FILE = Path(__file__).resolve().parents[1] / "secrets" / "todoist_token.txt"
ACTION_LOG_PATH = Path(__file__).resolve().parents[2] / "00-Control" / "Agent_Action_Log.md"
AGENT_LABEL = "AI_Generated"
AGENT_LABEL_MATCHES = {"agent", "@agent", "ai_generated", "ai-generated"}
TASK_FIELD_ALLOWLIST = {
    "content",
    "description",
    "project_id",
    "section_id",
    "parent_id",
    "order",
    "labels",
    "priority",
    "due_string",
    "due_date",
    "due_datetime",
    "due_lang",
    "deadline_date",
    "deadline_lang",
    "duration",
    "duration_unit",
}
TASK_UPDATE_FIELD_ALLOWLIST = {
    "content",
    "description",
    "labels",
    "priority",
    "due_string",
    "due_date",
    "due_datetime",
    "due_lang",
    "deadline_date",
    "deadline_lang",
    "duration",
    "duration_unit",
}
TASK_MOVE_FIELD_ALLOWLIST = {"project_id", "section_id", "parent_id"}


def load_api_token(required=True):
    token = os.environ.get("TODOIST_API_TOKEN", "").strip()
    token_file = Path(os.environ.get("TODOIST_TOKEN_FILE", DEFAULT_TOKEN_FILE)).expanduser()

    if not token and token_file.exists():
        token = token_file.read_text(encoding="utf-8").strip()

    if required and not token:
        print(
            "Missing Todoist token. Set TODOIST_API_TOKEN or create "
            f"{DEFAULT_TOKEN_FILE.as_posix()}."
        )
        sys.exit(1)

    return token


def headers():
    token = load_api_token(required=True)
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def read_json_file(json_filepath):
    with open(json_filepath, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if isinstance(data, dict) and isinstance(data.get("payload"), list):
        data = data["payload"]
    if not isinstance(data, list):
        raise ValueError("Payload must be a JSON array of parent tasks.")
    return data


def normalize_labels(task_data):
    labels = task_data.get("labels", [])
    if not isinstance(labels, list):
        labels = []
    if AGENT_LABEL not in labels:
        labels.append(AGENT_LABEL)
    return labels


def build_task_payload(task_data, parent_id=None):
    payload = {}
    for key in TASK_FIELD_ALLOWLIST:
        if key in task_data and task_data[key] not in (None, ""):
            payload[key] = task_data[key]
    payload["content"] = task_data["content"]
    payload["labels"] = normalize_labels(task_data)
    if parent_id:
        payload["parent_id"] = parent_id
    return payload


def is_agent_task(task):
    labels = [str(label).lower().strip() for label in task.get("labels", [])]
    return any(label in AGENT_LABEL_MATCHES for label in labels)


def add_single_task(task_data):
    try:
        url = f"{BASE_URL}/tasks"
        task_data["labels"] = normalize_labels(task_data)
        data = json.dumps(task_data, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers(), method="POST")
        with urllib.request.urlopen(req) as response:
            res_data = json.loads(response.read().decode())
            return res_data["id"]
    except urllib.error.URLError as e:
        print(f"Error adding task: {e}")
        if hasattr(e, "read"):
            print(e.read().decode())
        return None


def request_json(path, method="GET", payload=None):
    url = f"{BASE_URL}{path}"
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers(), method=method)
    with urllib.request.urlopen(req) as response:
        body = response.read().decode()
        if not body:
            return None
        return json.loads(body)


def normalize_result_list(res):
    if isinstance(res, dict):
        results = res.get("results")
        if isinstance(results, list):
            return results
        return [res]
    if isinstance(res, list):
        return res
    return []


def fetch_projects_raw():
    return normalize_result_list(request_json("/projects"))


def fetch_project_map():
    projects = fetch_projects_raw()
    return {project.get("name"): project for project in projects if isinstance(project, dict)}


def project_summaries():
    projects = fetch_projects_raw()
    return [
        {
            "id": project.get("id"),
            "name": project.get("name"),
            "is_inbox_project": project.get("is_inbox_project"),
            "url": project.get("url"),
        }
        for project in projects
        if isinstance(project, dict)
    ]


def print_projects():
    result = project_summaries()
    print(json.dumps(result, ensure_ascii=False, indent=2))


def fetch_task_by_id(task_id):
    return request_json(f"/tasks/{urllib.parse.quote(str(task_id))}")


def collect_tasks(include_all=False):
    all_tasks = []
    cursor = ""
    while True:
        url = f"{BASE_URL}/tasks"
        if cursor:
            url += f"?cursor={urllib.parse.quote(cursor)}"
        req = urllib.request.Request(url, headers=headers())
        with urllib.request.urlopen(req) as response:
            res = json.loads(response.read().decode())
            tasks_list = res.get("results", res)
            if isinstance(tasks_list, list):
                all_tasks.extend(tasks_list)
            else:
                all_tasks.append(res)
            cursor = res.get("next_cursor") if isinstance(res, dict) else None
            if not cursor:
                break

    filtered = all_tasks if include_all else [task for task in all_tasks if is_agent_task(task)]
    return [
            {
                "id": task["id"],
                "content": task["content"],
                "description": task.get("description", ""),
                "labels": task.get("labels", []),
                "is_agent_task": is_agent_task(task),
                "project_id": task.get("project_id"),
                "section_id": task.get("section_id"),
                "parent_id": task.get("parent_id"),
                "priority": task.get("priority"),
                "due": task.get("due"),
                "deadline": task.get("deadline"),
                "url": task.get("url"),
            }
            for task in filtered
        ]


def fetch_tasks(include_all=False):
    try:
        result = collect_tasks(include_all=include_all)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"Error fetching tasks: {e}")
        sys.exit(1)


def close_task(task_id):
    try:
        url = f"{BASE_URL}/tasks/{task_id}/close"
        req = urllib.request.Request(url, headers=headers(), method="POST")
        with urllib.request.urlopen(req) as response:
            if response.status == 204:
                print(f"Task {task_id} closed successfully.")
                return True
            else:
                print(f"Failed to close task {task_id}. Status: {response.status}")
                return False
    except urllib.error.URLError as e:
        print(f"Error closing task: {e}")
        return False


def update_task(task_id, update_data):
    payload = {}
    for key in TASK_UPDATE_FIELD_ALLOWLIST:
        if key in update_data:
            payload[key] = update_data[key]
    if "labels" in payload:
        payload["labels"] = normalize_labels(update_data)
    if not payload:
        return None
    return request_json(f"/tasks/{urllib.parse.quote(str(task_id))}", method="POST", payload=payload)


def move_task(task_id, move_data):
    payload = {}
    for key in TASK_MOVE_FIELD_ALLOWLIST:
        if key in move_data and move_data[key] not in (None, ""):
            payload[key] = move_data[key]
    if not payload:
        return None
    return request_json(f"/tasks/{urllib.parse.quote(str(task_id))}/move", method="POST", payload=payload)


def verify_task(created_task, expected):
    mismatches = []
    due = created_task.get("due") or {}
    deadline = created_task.get("deadline") or {}
    labels = created_task.get("labels") or []
    description = created_task.get("description") or ""

    if created_task.get("content") != expected["content"]:
        mismatches.append("content")
    if expected.get("project_id") and str(created_task.get("project_id")) != str(expected["project_id"]):
        mismatches.append("project_id")
    if expected.get("due_datetime"):
        actual_datetime = due.get("datetime")
        actual_date = due.get("date")
        actual_string = due.get("string")
        expected_local = expected["due_datetime"][:16].replace("T", " ")
        expected_utc = (
            datetime.fromisoformat(expected["due_datetime"])
            .astimezone(timezone.utc)
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
        due_matches = (
            bool(actual_datetime and actual_datetime.startswith(expected["due_datetime"][:16]))
            or actual_string == expected_local
            or actual_date == expected_utc
            or actual_date == expected["due_datetime"][:10]
        )
        if not due_matches:
            mismatches.append("due_datetime")
    if expected.get("due_string"):
        actual_string = due.get("string")
        actual_date = due.get("date")
        if actual_string != expected["due_string"] and actual_date != expected["due_string"]:
            mismatches.append("due_string")
    if expected.get("due_date"):
        actual_date = due.get("date")
        if actual_date != expected["due_date"]:
            mismatches.append("due_date")
    for label in expected.get("labels", []):
        if label not in labels:
            mismatches.append(f"label:{label}")
    for required_text in expected.get("description_contains", []):
        if required_text not in description:
            mismatches.append(f"description:{required_text}")
    if expected.get("deadline_date"):
        actual_deadline = deadline.get("date") if isinstance(deadline, dict) else None
        if actual_deadline != expected["deadline_date"]:
            mismatches.append("deadline_date")

    return mismatches


def verify_written_task(task_id, expected):
    fetched = fetch_task_by_id(task_id)
    mismatches = []
    if not isinstance(fetched, dict):
        return ["fetch"]

    for key in ["content", "project_id", "section_id", "parent_id", "priority"]:
        if key in expected and expected.get(key) not in (None, ""):
            if str(fetched.get(key)) != str(expected.get(key)):
                mismatches.append(key)

    if "description" in expected:
        if (fetched.get("description") or "") != (expected.get("description") or ""):
            mismatches.append("description")
    elif "source:" not in (fetched.get("description") or "").lower():
        mismatches.append("description:source")

    due = fetched.get("due") or {}
    if expected.get("due_string"):
        if due.get("string") != expected["due_string"] and due.get("date") != expected["due_string"]:
            mismatches.append("due_string")
    if expected.get("due_date") and due.get("date") != expected["due_date"]:
        mismatches.append("due_date")
    if expected.get("due_datetime"):
        local_display = expected["due_datetime"][:16].replace("T", " ")
        actual_date = due.get("date")
        actual_datetime = due.get("datetime")
        expected_utc = (
            datetime.fromisoformat(expected["due_datetime"])
            .astimezone(timezone.utc)
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
        if not (
            (actual_datetime and actual_datetime.startswith(expected["due_datetime"][:16]))
            or due.get("string") == local_display
            or actual_date == expected_utc
            or actual_date == expected["due_datetime"][:10]
        ):
            mismatches.append("due_datetime")

    deadline = fetched.get("deadline") or {}
    if expected.get("deadline_date"):
        if deadline.get("date") != expected["deadline_date"]:
            mismatches.append("deadline_date")

    if "labels" in expected:
        actual_labels = fetched.get("labels") or []
        for label in normalize_labels(expected):
            if label not in actual_labels:
                mismatches.append(f"label:{label}")

    return mismatches


def todoist_smoke_test(project_name="Career"):
    project_map = fetch_project_map()
    project = project_map.get(project_name)
    if not project:
        available = ", ".join(sorted(project_map)) or "(none)"
        raise ValueError(f"Todoist project not found: {project_name}. Available projects: {available}")

    now = datetime.now(timezone(timedelta(hours=9)))
    due_at = (now + timedelta(days=1)).replace(microsecond=0)
    content = f"[{due_at.strftime('%Y-%m-%d %H:%M')}] VOTES smoke test - auto close"
    action_id = f"smoke_{now.strftime('%Y%m%d_%H%M%S')}"
    labels = ["VOTES_SMOKE_TEST", "AI_Generated"]
    payload = {
        "content": content,
        "description": (
            "source: VOTES Todoist smoke_test\n"
            f"action_id: {action_id}\n"
            "purpose: create -> fetch -> verify -> close API check\n"
            "expected: due field, project, labels, and description are readable after creation"
        ),
        "project_id": project["id"],
        "labels": labels,
        "due_datetime": due_at.isoformat(),
        "due_lang": "en",
        "priority": 4,
    }

    task_id = add_single_task(payload)
    if not task_id:
        raise RuntimeError("Todoist smoke test failed during create.")

    fetched = fetch_task_by_id(task_id)
    expected = {
        "content": content,
        "project_id": project["id"],
        "due_datetime": due_at.isoformat(),
        "labels": labels,
        "description_contains": ["source: VOTES Todoist smoke_test", f"action_id: {action_id}"],
    }
    mismatches = verify_task(fetched, expected)
    closed = close_task(task_id)

    result = {
        "ok": not mismatches and closed,
        "project": {"name": project_name, "id": project["id"]},
        "created_task_id": task_id,
        "created_task_url": fetched.get("url"),
        "checks": {
            "created": True,
            "fetched": bool(fetched),
            "verified": not mismatches,
            "closed": closed,
        },
        "expected": expected,
        "fetched_summary": {
            "content": fetched.get("content"),
            "project_id": fetched.get("project_id"),
            "due": fetched.get("due"),
            "deadline": fetched.get("deadline"),
            "labels": fetched.get("labels"),
            "description": fetched.get("description"),
        },
        "mismatches": mismatches,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    append_log_row(
        "Todoist",
        "source: VOTES Todoist smoke_test",
        "创建、回读、验证并关闭测试任务",
        f"{content} (ID: {task_id})",
        f"project={project_name}; due_datetime={due_at.isoformat()}; labels={','.join(labels)}; mismatches={mismatches}",
        "测试任务已关闭；未创建真实生活任务；未投递、报名、回复、付款、归档或删除项目",
    )
    if mismatches or not closed:
        sys.exit(1)


def validate_task(parent, index):
    if not isinstance(parent, dict):
        raise ValueError(f"Task {index} must be an object.")
    if not parent.get("content"):
        raise ValueError(f"Task {index} is missing content.")
    if "description" not in parent:
        raise ValueError(f"Task {index} is missing description with source.")
    if "source:" not in str(parent.get("description", "")).lower():
        raise ValueError(f"Task {index} description must include a source: line.")
    subtasks = parent.get("subtasks", [])
    if subtasks is not None and not isinstance(subtasks, list):
        raise ValueError(f"Task {index} subtasks must be an array.")
    priority = parent.get("priority")
    if priority is not None and priority not in (1, 2, 3, 4):
        raise ValueError(f"Task {index} priority must be 1, 2, 3, or 4.")
    if ("duration" in parent) != ("duration_unit" in parent):
        raise ValueError(f"Task {index} duration and duration_unit must be provided together.")
    for sub_index, sub in enumerate(subtasks or [], start=1):
        if not isinstance(sub, dict) or not sub.get("content"):
            raise ValueError(f"Task {index}.{sub_index} is missing content.")
        sub_priority = sub.get("priority")
        if sub_priority is not None and sub_priority not in (1, 2, 3, 4):
            raise ValueError(f"Task {index}.{sub_index} priority must be 1, 2, 3, or 4.")
        if ("duration" in sub) != ("duration_unit" in sub):
            raise ValueError(
                f"Task {index}.{sub_index} duration and duration_unit must be provided together."
            )


def validate_close_item(item, index):
    if not isinstance(item, dict):
        raise ValueError(f"Close item {index} must be an object.")
    if not item.get("id"):
        raise ValueError(f"Close item {index} is missing id.")
    if not item.get("source"):
        raise ValueError(f"Close item {index} is missing source.")
    if not item.get("reason"):
        raise ValueError(f"Close item {index} is missing reason.")


def validate_update_item(item, index):
    if not isinstance(item, dict):
        raise ValueError(f"Update item {index} must be an object.")
    if not item.get("id"):
        raise ValueError(f"Update item {index} is missing id.")
    if not item.get("source"):
        raise ValueError(f"Update item {index} is missing source.")
    if not item.get("reason"):
        raise ValueError(f"Update item {index} is missing reason.")
    update_keys = [key for key in TASK_UPDATE_FIELD_ALLOWLIST if key in item]
    move_keys = [key for key in TASK_MOVE_FIELD_ALLOWLIST if key in item and item[key] not in (None, "")]
    if not update_keys and not move_keys:
        raise ValueError(f"Update item {index} has no supported update or move fields.")
    priority = item.get("priority")
    if priority is not None and priority not in (1, 2, 3, 4):
        raise ValueError(f"Update item {index} priority must be 1, 2, 3, or 4.")
    if ("duration" in item) != ("duration_unit" in item):
        raise ValueError(f"Update item {index} duration and duration_unit must be provided together.")


def extract_basis(description):
    for line in str(description).splitlines():
        if line.lower().startswith("source"):
            return line.strip()
    return "source: payload description"


def ensure_action_log():
    if ACTION_LOG_PATH.exists():
        return
    ACTION_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    ACTION_LOG_PATH.write_text(
        "# Agent Action Log\n\n"
        "这里记录 Agent 自动执行或执行后汇报的动作。用途是让用户能检查："
        "Agent 做了什么、来源是什么、有没有越过边界。\n\n"
        "| Time | System | Source | Action | Target | Basis | User Review |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n",
        encoding="utf-8",
    )


def sanitize_cell(value):
    return str(value).replace("|", "/").replace("\n", " ").strip()


def append_log_row(system, source, action, target, basis, user_review):
    ensure_action_log()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    row = (
        f"| {now} | {sanitize_cell(system)} | {sanitize_cell(source)} | "
        f"{sanitize_cell(action)} | {sanitize_cell(target)} | "
        f"{sanitize_cell(basis)} | {sanitize_cell(user_review)} |\n"
    )
    with ACTION_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(row)


def append_action_log(content, task_id, description, subtask_count):
    basis = extract_basis(description)
    target = f"{content} (ID: {task_id}; subtasks: {subtask_count})"
    append_log_row(
        "Todoist",
        basis,
        "创建任务",
        target,
        basis,
        "无需用户处理；未执行投递、报名、回复或付款",
    )


def append_close_action_log(item):
    source = item.get("source", "source: close payload")
    target = item.get("content") or item["id"]
    basis = item.get("reason", source)
    append_log_row(
        "Todoist",
        source,
        "关闭任务",
        f"{target} (ID: {item['id']})",
        basis,
        "无需用户处理；未执行投递、报名、回复、付款、归档或删除项目",
    )


def append_update_action_log(item):
    source = item.get("source", "source: update payload")
    target = item.get("content") or item["id"]
    basis = item.get("reason", source)
    touched = sorted(
        [key for key in TASK_UPDATE_FIELD_ALLOWLIST | TASK_MOVE_FIELD_ALLOWLIST if key in item]
    )
    append_log_row(
        "Todoist",
        source,
        "更新任务",
        f"{target} (ID: {item['id']}; fields: {', '.join(touched)})",
        basis,
        "无需用户处理；未执行投递、报名、回复、付款、归档或删除项目",
    )


def append_verification_failure_log(system, source, action, target, mismatches):
    append_log_row(
        system,
        source,
        action,
        target,
        f"post-commit verification mismatches={mismatches}",
        "需要 Review Queue / System Issues；未执行投递、报名、回复、付款、归档或删除项目",
    )


def dry_run(json_filepath):
    try:
        tasks_list = read_json_file(json_filepath)
        for index, parent in enumerate(tasks_list, start=1):
            validate_task(parent, index)
        print(f"Dry run OK: {len(tasks_list)} parent task(s).")
        for parent in tasks_list:
            due = parent.get("due_string") or parent.get("due_datetime") or "no due"
            subtasks = parent.get("subtasks", [])
            print(f"- {parent['content']} ({due}), {len(subtasks)} subtask(s)")
    except Exception as e:
        print(f"Dry run failed: {e}")
        sys.exit(1)


def bulk_add(json_filepath):
    try:
        tasks_list = read_json_file(json_filepath)
        for index, parent in enumerate(tasks_list, start=1):
            validate_task(parent, index)

        verification_failures = []
        for parent in tasks_list:
            parent_data = build_task_payload(parent)
            parent_id = add_single_task(parent_data)
            if parent_id:
                print(f"Created parent task: {parent['content']} (ID: {parent_id})")
                created_subtasks = 0
                task_mismatches = []
                parent_mismatches = verify_written_task(parent_id, parent_data)
                if parent_mismatches:
                    task_mismatches.extend(parent_mismatches)
                    verification_failures.append(f"{parent_id}:{','.join(parent_mismatches)}")
                    append_verification_failure_log(
                        "Todoist",
                        extract_basis(parent.get("description", "")),
                        "创建任务后验证失败",
                        f"{parent['content']} (ID: {parent_id})",
                        parent_mismatches,
                    )

                for sub in parent.get("subtasks", []):
                    sub_data = build_task_payload(sub, parent_id=parent_id)
                    sub_id = add_single_task(sub_data)
                    if sub_id:
                        created_subtasks += 1
                        print(f"  -> Created subtask: {sub['content']} (ID: {sub_id})")
                        sub_mismatches = verify_written_task(sub_id, sub_data)
                        if sub_mismatches:
                            task_mismatches.extend([f"sub:{mismatch}" for mismatch in sub_mismatches])
                            verification_failures.append(f"{sub_id}:{','.join(sub_mismatches)}")
                            append_verification_failure_log(
                                "Todoist",
                                extract_basis(sub.get("description", parent.get("description", ""))),
                                "创建子任务后验证失败",
                                f"{sub['content']} (ID: {sub_id})",
                                sub_mismatches,
                            )
                if not task_mismatches:
                    append_action_log(
                        parent["content"],
                        parent_id,
                        parent.get("description", ""),
                        created_subtasks,
                    )
            else:
                print(f"Failed to create parent task: {parent['content']}")
                verification_failures.append(f"create_failed:{parent['content']}")
        if verification_failures:
            print(f"Post-commit verification failed: {'; '.join(verification_failures)}")
            sys.exit(1)
    except Exception as e:
        print(f"Error in bulk_add: {e}")
        sys.exit(1)


def read_close_json_file(json_filepath):
    with open(json_filepath, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if isinstance(data, dict) and isinstance(data.get("payload"), list):
        data = data["payload"]
    if not isinstance(data, list):
        raise ValueError("Close payload must be a JSON array.")
    return data


def dry_run_close(json_filepath):
    try:
        close_items = read_close_json_file(json_filepath)
        for index, item in enumerate(close_items, start=1):
            validate_close_item(item, index)
        print(f"Dry run OK: {len(close_items)} task(s) to close.")
        for item in close_items:
            title = item.get("content") or item["id"]
            print(f"- {title}: {item['reason']}")
    except Exception as e:
        print(f"Dry run close failed: {e}")
        sys.exit(1)


def bulk_close(json_filepath):
    try:
        close_items = read_close_json_file(json_filepath)
        for index, item in enumerate(close_items, start=1):
            validate_close_item(item, index)

        failures = []
        for item in close_items:
            if close_task(item["id"]):
                append_close_action_log(item)
            else:
                failures.append(item["id"])

        if failures:
            print(f"Failed to close {len(failures)} task(s): {', '.join(failures)}")
            sys.exit(1)
    except Exception as e:
        print(f"Error in bulk_close: {e}")
        sys.exit(1)


def read_update_json_file(json_filepath):
    with open(json_filepath, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if isinstance(data, dict) and isinstance(data.get("payload"), list):
        data = data["payload"]
    if not isinstance(data, list):
        raise ValueError("Update payload must be a JSON array.")
    return data


def dry_run_update(json_filepath):
    try:
        update_items = read_update_json_file(json_filepath)
        for index, item in enumerate(update_items, start=1):
            validate_update_item(item, index)
        print(f"Dry run OK: {len(update_items)} task(s) to update/move.")
        for item in update_items:
            touched = sorted(
                [key for key in TASK_UPDATE_FIELD_ALLOWLIST | TASK_MOVE_FIELD_ALLOWLIST if key in item]
            )
            title = item.get("content") or item["id"]
            print(f"- {title}: {', '.join(touched)}; reason: {item['reason']}")
    except Exception as e:
        print(f"Dry run update failed: {e}")
        sys.exit(1)


def bulk_update(json_filepath):
    try:
        update_items = read_update_json_file(json_filepath)
        for index, item in enumerate(update_items, start=1):
            validate_update_item(item, index)

        failures = []
        for item in update_items:
            try:
                move_task(item["id"], item)
                update_task(item["id"], item)
                mismatches = verify_written_task(item["id"], item)
                if mismatches:
                    print(f"Updated task but verification failed: {item.get('content') or item['id']} (ID: {item['id']})")
                    append_verification_failure_log(
                        "Todoist",
                        item.get("source", "source: update payload"),
                        "更新任务后验证失败",
                        f"{item.get('content') or item['id']} (ID: {item['id']})",
                        mismatches,
                    )
                    failures.append(f"{item['id']}:{','.join(mismatches)}")
                    continue
                append_update_action_log(item)
                print(f"Updated and verified task: {item.get('content') or item['id']} (ID: {item['id']})")
            except Exception as exc:
                print(f"Failed to update task {item['id']}: {exc}")
                failures.append(item["id"])

        if failures:
            print(f"Failed to update {len(failures)} task(s): {', '.join(failures)}")
            sys.exit(1)
    except Exception as e:
        print(f"Error in bulk_update: {e}")
        sys.exit(1)


def schema():
    sample = {
        "bulk_add": [
            {
                "content": "[2026-06-12 10:00] 父任务标题",
                "description": "source: Current Conversation\nvault: [[Some/Note]]",
                "due_string": "2026-06-12 10:00",
                "project_id": "optional_project_id",
                "section_id": "optional_section_id",
                "labels": ["Career", "Interview"],
                "priority": 3,
                "duration": 60,
                "duration_unit": "minute",
                "subtasks": [
                    {
                        "content": "子任务标题",
                        "description": "source: same as parent",
                        "labels": ["Career", "Interview"],
                    }
                ],
            }
        ],
        "bulk_close": [
            {
                "id": "todoist_task_id",
                "content": "optional task title",
                "source": "source: Current Conversation",
                "reason": "用户明确说已完成，且标题/日期/描述匹配",
            }
        ],
        "bulk_update": [
            {
                "id": "todoist_task_id",
                "content": "[2026-06-12 10:00] 更新后的标题",
                "description": "source: Current Conversation\nreason: fix planned due/context",
                "due_string": "2026-06-12 10:00",
                "project_id": "optional_project_id_for_move",
                "labels": ["Career", "Interview"],
                "source": "source: Current Conversation",
                "reason": "日期/项目/描述需要按来源校准",
            }
        ],
        "smoke_test": "python .agents/scripts/todoist_write_cli.py smoke_test [project_name]",
        "preferred_read_entrypoint": "python .agents/scripts/todoist_read_cli.py",
        "preferred_write_entrypoint": "python .agents/scripts/todoist_write_cli.py",
        "compatibility_core": "python .agents/scripts/todoist_agent_cli.py",
        "post_commit_verification": {
            "bulk_add": "fetch created parent/subtasks and verify content, project/parent, due/deadline, labels, description, priority",
            "bulk_update": "fetch updated task and verify touched update/move fields",
            "bulk_close": "close endpoint success is required; delete is not exposed",
        },
        "supported_task_fields": sorted(TASK_FIELD_ALLOWLIST),
        "supported_update_fields": sorted(TASK_UPDATE_FIELD_ALLOWLIST | TASK_MOVE_FIELD_ALLOWLIST),
    }
    print(json.dumps(sample, ensure_ascii=False, indent=2))


def usage():
    print(
        "Usage: python todoist_agent_cli.py "
        "[schema | projects | fetch | fetch_all | close <task_id> | dry_run <json_file> | "
        "bulk_add <json_file> | dry_run_update <json_file> | bulk_update <json_file> | "
        "dry_run_close <json_file> | bulk_close <json_file> | "
        "smoke_test [project_name]]"
    )


if __name__ == "__main__":
    if len(sys.argv) < 2:
        usage()
        sys.exit(1)

    command = sys.argv[1]
    if command == "schema":
        schema()
    elif command == "projects":
        print_projects()
    elif command == "fetch":
        fetch_tasks()
    elif command == "fetch_all":
        fetch_tasks(include_all=True)
    elif command == "close" and len(sys.argv) == 3:
        if not close_task(sys.argv[2]):
            sys.exit(1)
    elif command == "dry_run" and len(sys.argv) == 3:
        dry_run(sys.argv[2])
    elif command == "bulk_add" and len(sys.argv) == 3:
        bulk_add(sys.argv[2])
    elif command == "dry_run_update" and len(sys.argv) == 3:
        dry_run_update(sys.argv[2])
    elif command == "bulk_update" and len(sys.argv) == 3:
        bulk_update(sys.argv[2])
    elif command == "dry_run_close" and len(sys.argv) == 3:
        dry_run_close(sys.argv[2])
    elif command == "bulk_close" and len(sys.argv) == 3:
        bulk_close(sys.argv[2])
    elif command == "smoke_test":
        project_name = sys.argv[2] if len(sys.argv) == 3 else "Career"
        try:
            todoist_smoke_test(project_name)
        except Exception as exc:
            print(f"Todoist smoke test failed: {exc}")
            sys.exit(1)
    else:
        usage()
        sys.exit(1)
