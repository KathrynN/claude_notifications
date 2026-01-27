#!/usr/bin/env python3
"""Save tool context for permission notifications to use."""
import json
import sys

stdin = sys.stdin.read()
data = json.loads(stdin)

# Save the last tool details for Notification hook to read
# Include full tool_input for Edit to show old_string/new_string
with open('/tmp/claude-last-tool.json', 'w') as f:
    json.dump({
        'tool_name': data.get('tool_name', ''),
        'tool_input': data.get('tool_input', {}),
    }, f, indent=2)
