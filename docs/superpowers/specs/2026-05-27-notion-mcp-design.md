# Notion MCP Local Server — Design Spec

**Date:** 2026-05-27  
**Project:** morning-briefing  
**Location:** `~/Documents/GitHub/morning-briefing/notion-mcp/server.py`

---

## Purpose

Replace semantic Notion MCP queries in the morning briefing with direct, structured Notion API queries. The remote `mcp.notion.com/mcp` only supports fuzzy search; this local server exposes precise database filters (by date, status, priority) as MCP tools.

---

## Architecture

Single `server.py` using `mcp` stdio transport. No package structure — scope doesn't warrant it. Three tools, one shared Notion client instance, one shared pagination helper.

```
notion-mcp/
├── server.py          # MCP server — all logic here
├── requirements.txt   # Pinned dependencies
├── .env               # NOTION_TOKEN (gitignored)
└── .env.example       # Template for setup
```

---

## Auth

`NOTION_TOKEN` is loaded with the following precedence (higher wins):

1. **Environment variable** — set in launchd `EnvironmentVariables` block for production
2. **`.env` file** — loaded via `python-dotenv` for local development

The server calls `load_dotenv()` at startup; if the env var is already set (by launchd), it takes precedence.

---

## Tools

### `get_todays_tasks`
- **Filter:** Status = "Next Action" AND Due Date = today (America/New_York)
- **Returns:** All matching tasks, sorted: Daily Highlight=true first, then Priority (Urgent → High → Medium → Low)
- **Shape:** `[{name, status, priority, due_date, daily_highlight, project}]`

### `get_upcoming_tasks`
- **Filter:** Status = "Next Action" AND Due Date in next 7 days (not today), America/New_York
- **Returns:** Same shape and sort as `get_todays_tasks`

### `get_active_projects`
- **Filter:** Status = "In Progress" AND Archive = false
- **Returns:** `[{project_name, status}]`, in API order

---

## Timezone

Uses `zoneinfo.ZoneInfo("America/New_York")` (Python 3.9+ stdlib). No pytz dependency.

Today's date is computed as `datetime.now(ZoneInfo("America/New_York")).date()`.

---

## Pagination

A single `_paginate(query_fn, params)` helper loops `start_cursor` / `has_more` until the Notion API signals completion. All three tools use it. In practice, result sets will be small (well under 100 items), but the helper ensures correctness if the DB grows.

---

## Error Handling

Each tool wraps its Notion calls in `try/except`. On failure:
- Tasks tools return `{"error": "<message>", "tasks": []}`
- Projects tool returns `{"error": "<message>", "projects": []}`

The server never raises an unhandled exception — a crash would silently break the 6am briefing.

---

## Dependencies

| Package | Purpose |
|---------|---------|
| `mcp` | MCP stdio server |
| `notion-client` | Notion API client |
| `python-dotenv` | `.env` loading |

All versions pinned in `requirements.txt`.

---

## Notion DB IDs

| DB | ID |
|----|----|
| Tasks | `6677b810-8c71-4ae4-8e46-a36bac2dfa0c` |
| Projects | `3d6d69e4-e733-49fc-9117-b7e14592e192` |

---

## Integration

This server is registered in Claude's **global MCP config** (not project-level), so it is available to the launchd `claude -p` headless process that runs the morning briefing at 6am ET.

The morning briefing prompt (`prompts/morning-briefing-prompt.md`) will be updated to call `get_todays_tasks` and `get_active_projects` instead of querying `mcp.notion.com/mcp` via `collection://` URIs.

---

## What's Out of Scope

- No write operations (creating/updating tasks)
- No filtering by project
- No caching
- No HTTP transport (stdio only)
