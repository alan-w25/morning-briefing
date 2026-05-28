#!/bin/bash
exec /opt/homebrew/bin/claude \
  --dangerously-skip-permissions \
  --model claude-sonnet-4-6 \
  --mcp-config /Users/alanwu/.mcp.json \
  --channels plugin:imessage@claude-plugins-official \
  -p "$(cat /Users/alanwu/.claude/morning-briefing-prompt.md)"
