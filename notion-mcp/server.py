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


if __name__ == "__main__":
    mcp.run()
