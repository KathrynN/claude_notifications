#!/usr/bin/env python3
"""Save tool context for permission notifications to use."""
import json
import os
import sys

stdin = sys.stdin.read()
data = json.loads(stdin)

# Use session name in filename to avoid race conditions between Claude instances
session = os.environ.get('CLAUDE_TMUX_SESSION', 'default')
context_file = f'/tmp/claude-last-tool-{session}.json'

# Save the last tool details for Notification hook to read
# Include full tool_input for Edit to show old_string/new_string
with open(context_file, 'w') as f:
    json.dump({
        'tool_name': data.get('tool_name', ''),
        'tool_input': data.get('tool_input', {}),
    }, f, indent=2)
