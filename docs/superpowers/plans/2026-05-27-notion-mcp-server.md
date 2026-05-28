# Notion MCP Local Server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local Python MCP server that gives Claude precise, structured access to Alan's Notion Tasks and Projects databases via three tools: `get_todays_tasks`, `get_upcoming_tasks`, and `get_active_projects`.

**Architecture:** Single `server.py` using `mcp` stdio transport. One shared `AsyncClient` Notion instance, one `_paginate()` helper used by all tools, three `@mcp.tool()` decorated functions. Auth loads from `.env` with launchd env var taking precedence.

**Tech Stack:** Python 3.10, `mcp==1.27.0`, `notion-client==3.1.0`, `python-dotenv==1.0.1`, `zoneinfo` (stdlib)

---

## File Map

| File | Action | Responsibility |
|------|--------|---------------|
| `notion-mcp/requirements.txt` | Create | Pinned dependencies |
| `notion-mcp/.env.example` | Create | Token template |
| `notion-mcp/.gitignore` | Create | Exclude `.env` |
| `notion-mcp/server.py` | Create | MCP server — all tools, pagination, error handling |
| `prompts/morning-briefing-prompt.md` | Modify | Swap `collection://` queries for local MCP tool calls |

---

## Task 1: Scaffold dependencies and environment files

**Files:**
- Create: `notion-mcp/requirements.txt`
- Create: `notion-mcp/.env.example`
- Create: `notion-mcp/.gitignore`

- [ ] **Step 1: Write requirements.txt**

```
mcp==1.27.0
notion-client==3.1.0
python-dotenv==1.0.1
```

- [ ] **Step 2: Write .env.example**

```
NOTION_TOKEN=your_notion_internal_integration_token_here
```

- [ ] **Step 3: Write .gitignore**

```
.env
__pycache__/
*.pyc
```

- [ ] **Step 4: Install notion-client**

Run: `pip3 install notion-client==3.1.0`

Expected output: `Successfully installed notion-client-3.1.0`

- [ ] **Step 5: Commit**

```bash
git add notion-mcp/requirements.txt notion-mcp/.env.example notion-mcp/.gitignore
git commit -m "feat: add notion-mcp dependency and env files"
```

---

## Task 2: Write server.py — skeleton, auth, and pagination helper

**Files:**
- Create: `notion-mcp/server.py`

- [ ] **Step 1: Write the skeleton with auth loading and pagination helper**

```python
#!/usr/bin/env python3
"""
Local MCP server for Alan's Notion Tasks and Projects databases.
Provides structured, paginated queries via three tools.
Transport: stdio (for Claude Code / launchd headless use)
"""

import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from notion_client import AsyncClient
from notion_client.errors import APIResponseError

# Load .env first; if NOTION_TOKEN is already set (by launchd), it takes precedence
load_dotenv()

NOTION_TOKEN = os.environ.get("NOTION_TOKEN")
TASKS_DB_ID = "6677b810-8c71-4ae4-8e46-a36bac2dfa0c"
PROJECTS_DB_ID = "3d6d69e4-e733-49fc-9117-b7e14592e192"
ET = ZoneInfo("America/New_York")

PRIORITY_ORDER = {"Urgent": 0, "High": 1, "Medium": 2, "Low": 3}

mcp = FastMCP("notion-tasks")
notion = AsyncClient(auth=NOTION_TOKEN)


async def _paginate(query_fn, params: dict) -> list[dict]:
    """Exhaust all pages from a Notion database query, returning all results."""
    results = []
    cursor = None
    while True:
        if cursor:
            params["start_cursor"] = cursor
        response = await query_fn(**params)
        results.extend(response["results"])
        if not response.get("has_more"):
            break
        cursor = response.get("next_cursor")
    return results


def _extract_task(page: dict) -> dict:
    """Extract structured task fields from a raw Notion page object."""
    props = page["properties"]

    name = ""
    if props.get("Name", {}).get("title"):
        name = props["Name"]["title"][0]["plain_text"]

    status = props.get("Status", {}).get("select", {})
    status = status.get("name", "") if status else ""

    priority = props.get("Priority", {}).get("select", {})
    priority = priority.get("name", "") if priority else ""

    due_date = ""
    if props.get("Due Date", {}).get("date"):
        due_date = props["Due Date"]["date"].get("start", "")

    daily_highlight = props.get("Daily Highlight", {}).get("checkbox", False)

    project = ""
    relations = props.get("Project/Area", {}).get("relation", [])
    if relations:
        # Relation only gives IDs; use first relation's ID as project identifier.
        # Full project name resolution would require a separate API call per task —
        # out of scope for this server. The briefing prompt can use project ID or skip.
        project = relations[0].get("id", "")

    return {
        "name": name,
        "status": status,
        "priority": priority,
        "due_date": due_date,
        "daily_highlight": daily_highlight,
        "project": project,
    }


def _sort_tasks(tasks: list[dict]) -> list[dict]:
    """Sort tasks: Daily Highlight first, then by Priority (Urgent→High→Medium→Low)."""
    return sorted(
        tasks,
        key=lambda t: (
            0 if t["daily_highlight"] else 1,
            PRIORITY_ORDER.get(t["priority"], 99),
        ),
    )


if __name__ == "__main__":
    mcp.run()
```

- [ ] **Step 2: Verify the file is importable (syntax check)**

Run: `python3 -c "import ast; ast.parse(open('notion-mcp/server.py').read()); print('OK')"`

Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add notion-mcp/server.py
git commit -m "feat: add notion-mcp server skeleton with auth, pagination, and helpers"
```

---

## Task 3: Implement get_todays_tasks tool

**Files:**
- Modify: `notion-mcp/server.py` — add tool before `if __name__ == "__main__":`

- [ ] **Step 1: Add get_todays_tasks tool**

Insert this block immediately before the `if __name__ == "__main__":` line:

```python
@mcp.tool()
async def get_todays_tasks() -> str:
    """
    Return all Notion tasks with Status='Next Action' due today (America/New_York).
    Sorted: Daily Highlight first, then Urgent > High > Medium > Low.
    """
    today = datetime.now(ET).date().isoformat()  # e.g. "2026-05-27"
    try:
        pages = await _paginate(
            notion.databases.query,
            {
                "database_id": TASKS_DB_ID,
                "filter": {
                    "and": [
                        {
                            "property": "Status",
                            "select": {"equals": "Next Action"},
                        },
                        {
                            "property": "Due Date",
                            "date": {"equals": today},
                        },
                    ]
                },
            },
        )
        tasks = _sort_tasks([_extract_task(p) for p in pages])
        return json.dumps({"tasks": tasks})
    except APIResponseError as e:
        return json.dumps({"error": str(e), "tasks": []})
    except Exception as e:
        return json.dumps({"error": f"Unexpected error: {e}", "tasks": []})
```

- [ ] **Step 2: Syntax check**

Run: `python3 -c "import ast; ast.parse(open('notion-mcp/server.py').read()); print('OK')"`

Expected: `OK`

- [ ] **Step 3: Smoke test (requires NOTION_TOKEN in .env)**

Run:
```bash
cd notion-mcp && python3 -c "
import asyncio, json
from server import get_todays_tasks
result = asyncio.run(get_todays_tasks())
data = json.loads(result)
print('tasks count:', len(data.get('tasks', [])))
print('error:', data.get('error'))
print('first task:', data['tasks'][0] if data.get('tasks') else 'none')
"
```

Expected: prints task count (may be 0 if none due today), no `error` key (or error explains the issue).

- [ ] **Step 4: Commit**

```bash
git add notion-mcp/server.py
git commit -m "feat: implement get_todays_tasks MCP tool"
```

---

## Task 4: Implement get_upcoming_tasks tool

**Files:**
- Modify: `notion-mcp/server.py` — add tool before `if __name__ == "__main__":`

- [ ] **Step 1: Add get_upcoming_tasks tool**

Insert this block immediately before the `if __name__ == "__main__":` line (after `get_todays_tasks`):

```python
@mcp.tool()
async def get_upcoming_tasks() -> str:
    """
    Return all Notion tasks with Status='Next Action' due in the next 7 days
    (excluding today), in America/New_York timezone.
    Sorted: Daily Highlight first, then Urgent > High > Medium > Low.
    """
    today = datetime.now(ET).date()
    tomorrow = (today + timedelta(days=1)).isoformat()
    end_date = (today + timedelta(days=7)).isoformat()
    try:
        pages = await _paginate(
            notion.databases.query,
            {
                "database_id": TASKS_DB_ID,
                "filter": {
                    "and": [
                        {
                            "property": "Status",
                            "select": {"equals": "Next Action"},
                        },
                        {
                            "property": "Due Date",
                            "date": {"on_or_after": tomorrow},
                        },
                        {
                            "property": "Due Date",
                            "date": {"on_or_before": end_date},
                        },
                    ]
                },
            },
        )
        tasks = _sort_tasks([_extract_task(p) for p in pages])
        return json.dumps({"tasks": tasks})
    except APIResponseError as e:
        return json.dumps({"error": str(e), "tasks": []})
    except Exception as e:
        return json.dumps({"error": f"Unexpected error: {e}", "tasks": []})
```

- [ ] **Step 2: Syntax check**

Run: `python3 -c "import ast; ast.parse(open('notion-mcp/server.py').read()); print('OK')"`

Expected: `OK`

- [ ] **Step 3: Smoke test**

Run:
```bash
cd notion-mcp && python3 -c "
import asyncio, json
from server import get_upcoming_tasks
result = asyncio.run(get_upcoming_tasks())
data = json.loads(result)
print('tasks count:', len(data.get('tasks', [])))
print('error:', data.get('error'))
"
```

Expected: task count printed, no error.

- [ ] **Step 4: Commit**

```bash
git add notion-mcp/server.py
git commit -m "feat: implement get_upcoming_tasks MCP tool"
```

---

## Task 5: Implement get_active_projects tool

**Files:**
- Modify: `notion-mcp/server.py` — add tool before `if __name__ == "__main__":`

- [ ] **Step 1: Add get_active_projects tool**

Insert this block immediately before the `if __name__ == "__main__":` line (after `get_upcoming_tasks`):

```python
@mcp.tool()
async def get_active_projects() -> str:
    """
    Return all Notion projects with Status='In Progress' and Archive=false.
    Returns project name and status in API order.
    """
    try:
        pages = await _paginate(
            notion.databases.query,
            {
                "database_id": PROJECTS_DB_ID,
                "filter": {
                    "and": [
                        {
                            "property": "Status",
                            "select": {"equals": "In Progress"},
                        },
                        {
                            "property": "Archive",
                            "checkbox": {"equals": False},
                        },
                    ]
                },
            },
        )
        projects = []
        for page in pages:
            props = page["properties"]
            name = ""
            if props.get("Name", {}).get("title"):
                name = props["Name"]["title"][0]["plain_text"]
            status = props.get("Status", {}).get("select", {})
            status = status.get("name", "") if status else ""
            projects.append({"project_name": name, "status": status})
        return json.dumps({"projects": projects})
    except APIResponseError as e:
        return json.dumps({"error": str(e), "projects": []})
    except Exception as e:
        return json.dumps({"error": f"Unexpected error: {e}", "projects": []})
```

- [ ] **Step 2: Syntax check**

Run: `python3 -c "import ast; ast.parse(open('notion-mcp/server.py').read()); print('OK')"`

Expected: `OK`

- [ ] **Step 3: Smoke test**

Run:
```bash
cd notion-mcp && python3 -c "
import asyncio, json
from server import get_active_projects
result = asyncio.run(get_active_projects())
data = json.loads(result)
print('projects count:', len(data.get('projects', [])))
print('error:', data.get('error'))
print('first project:', data['projects'][0] if data.get('projects') else 'none')
"
```

Expected: project count printed, no error.

- [ ] **Step 4: Commit**

```bash
git add notion-mcp/server.py
git commit -m "feat: implement get_active_projects MCP tool"
```

---

## Task 6: Register server in Claude's global MCP config

**Files:**
- Modify: `~/.claude/settings.json` — add MCP server entry

- [ ] **Step 1: Check current MCP config**

Run: `cat ~/.claude/settings.json | python3 -m json.tool | grep -A5 "mcpServers"`

Note the existing structure so you add without breaking it.

- [ ] **Step 2: Add the notion-tasks server**

In `~/.claude/settings.json`, add to the `mcpServers` object:

```json
"notion-tasks": {
  "command": "python3",
  "args": ["/Users/alanwu/Documents/GitHub/morning-briefing/notion-mcp/server.py"],
  "env": {
    "NOTION_TOKEN": "<paste token here>"
  }
}
```

Replace `<paste token here>` with the actual `NOTION_TOKEN` value from `notion-mcp/.env`.

- [ ] **Step 3: Verify Claude can see the tools**

Run: `claude mcp list`

Expected: `notion-tasks` appears in the list with `get_todays_tasks`, `get_upcoming_tasks`, `get_active_projects`.

- [ ] **Step 4: Update launchd plist to include NOTION_TOKEN**

In `launchd/com.anthropic.claude-morning-briefing.plist`, add `NOTION_TOKEN` to the `EnvironmentVariables` dict:

```xml
<key>NOTION_TOKEN</key>
<string>your_actual_token_here</string>
```

The full `EnvironmentVariables` dict should look like:

```xml
<key>EnvironmentVariables</key>
<dict>
  <key>HOME</key>
  <string>/Users/alanwu</string>
  <key>PATH</key>
  <string>/Users/alanwu/.npm-global/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
  <key>NOTION_TOKEN</key>
  <string>your_actual_token_here</string>
</dict>
```

- [ ] **Step 5: Reload launchd job**

Run:
```bash
launchctl unload ~/Library/LaunchAgents/com.anthropic.claude-morning-briefing.plist 2>/dev/null; launchctl load ~/Library/LaunchAgents/com.anthropic.claude-morning-briefing.plist
```

Expected: no error output.

- [ ] **Step 6: Commit plist change (token must NOT be in the committed file)**

Make sure the plist you commit does NOT contain the real token — use a placeholder or keep the key absent and rely on `~/.claude/settings.json` env injection instead.

```bash
git add launchd/com.anthropic.claude-morning-briefing.plist
git commit -m "feat: add NOTION_TOKEN env key to launchd plist (value set locally)"
```

---

## Task 7: Update morning briefing prompt to use local MCP tools

**Files:**
- Modify: `prompts/morning-briefing-prompt.md`

- [ ] **Step 1: Replace the notion_tasks tool_call block**

Find this block (lines 18–31):
```
<tool_call id="notion_tasks">
Query Notion Tasks DB: collection://6677b810-8c71-4ae4-8e46-a36bac2dfa0c

API QUERY INSTRUCTIONS:
- Do NOT build a complex nested API filter.
- Build a simple Notion API filter that ONLY checks: Due Date equals today's exact date (format the payload using YYYY-MM-DD).

IN-MEMORY FILTERING INSTRUCTIONS:
Once you have retrieved all of today's tasks, evaluate them locally. ONLY keep the tasks where Status is "Next Action". 
Discard any tasks where the Status is "Completed", "Eliminated", or "Delegated".

DATA CAPTURE INSTRUCTIONS:
For every retained task, capture: Name, Priority, Due Date, Daily Highlight flag, Project/Area.
</tool_call>
```

Replace with:
```
<tool_call id="notion_tasks">
Call get_todays_tasks (notion-tasks MCP).
Returns JSON: {"tasks": [{name, status, priority, due_date, daily_highlight, project}]}
Tasks are pre-filtered to Status="Next Action", due today ET, sorted Daily Highlight first then by Priority.
</tool_call>
```

- [ ] **Step 2: Replace the notion_projects tool_call block**

Find this block (lines 33–38):
```
<tool_call id="notion_projects">
Query Notion Projects DB: collection://3d6d69e4-e733-49fc-9117-b7e14592e192
Filter: Status = "In Progress" AND Archive = false
Capture: Project name, linked tasks
Use this purely for context to understand which tasks belong to active work
</tool_call>
```

Replace with:
```
<tool_call id="notion_projects">
Call get_active_projects (notion-tasks MCP).
Returns JSON: {"projects": [{project_name, status}]}
Use purely for context — understand which tasks belong to active work.
</tool_call>
```

- [ ] **Step 3: Update the tools_available list**

Find:
```
- Notion MCP (mcp.notion.com/mcp): Tasks DB collection://6677b810-8c71-4ae4-8e46-a36bac2dfa0c | Projects DB collection://3d6d69e4-e733-49fc-9117-b7e14592e192
```

Replace with:
```
- Notion Tasks MCP (notion-tasks local server): get_todays_tasks, get_upcoming_tasks, get_active_projects
```

- [ ] **Step 4: Commit**

```bash
git add prompts/morning-briefing-prompt.md
git commit -m "feat: update morning briefing prompt to use local notion-tasks MCP"
```

---

## Task 8: End-to-end verification

- [ ] **Step 1: Run the server manually and confirm it starts**

Run: `cd notion-mcp && python3 server.py`

Expected: process starts and waits on stdin (MCP stdio mode). Press Ctrl+C to exit.

- [ ] **Step 2: Test all three tools via Claude Code**

In a Claude Code session, run:
```
Use get_todays_tasks and tell me what it returns
```
Then:
```
Use get_active_projects and tell me what it returns
```

Expected: structured JSON with real data from Notion (or empty lists if none match today's filters).

- [ ] **Step 3: Dry-run the briefing prompt**

Run:
```bash
claude -p /Users/alanwu/Documents/GitHub/morning-briefing/prompts/morning-briefing-prompt.md \
  --channels plugin:imessage@claude-plugins-official \
  --dangerously-skip-permissions 2>&1 | tail -20
```

Expected: "Briefing sent ✓ [timestamp]" — confirm the Notion tool calls succeed and no `collection://` errors appear.
