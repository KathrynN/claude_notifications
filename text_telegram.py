#!/usr/bin/env python3
import json
import subprocess
import sys
import urllib.parse
import urllib.request
import os

CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')
BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN')

if '--test' in sys.argv:
    with open('/tmp/claude-notify.json', 'r') as f:
        stdin = f.read()
else:
    stdin = sys.stdin.read()
    with open('/tmp/claude-notify.json', 'w') as f:
        f.write(stdin)

data = json.loads(stdin)

# Detect hook type based on payload structure
hook_type = data.get('hook_type', '')
message = None

if hook_type == 'Notification':
    # Permission request notification
    notification_type = data.get('notification_type', '')
    title = data.get('title', '')
    body = data.get('body', '')

    if notification_type == 'permission':
        message = f"🔐 Permission Required\n\n{title}\n\n{body}"
    else:
        message = f"📢 {title}\n\n{body}"

elif hook_type == 'PreToolUse' or data.get('tool_input'):
    # AskUserQuestion hook
    question = data.get('tool_input', {}).get('questions', [{}])[0].get('question', '')
    options = data.get('tool_input', {}).get('questions', [{}])[0].get('options', [])

    if options:
        message_parts = [question, "", "Options:"]
        for i, opt in enumerate(options, 1):
            label = opt.get('label', '')
            desc = opt.get('description', '')
            message_parts.append(f"{i}. {label}")
            if desc:
                message_parts.append(f"   {desc}")
        message = "\n".join(message_parts)
    else:
        message = question

    message = f"❓ Claude is asking:\n\n{message}"

else:
    # Fallback: try to extract any meaningful content
    message = f"📨 Claude notification:\n\n{json.dumps(data, indent=2)[:500]}"

question = message

print(f"Sending message to Telegram: {question}")

url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
post_data = urllib.parse.urlencode({
    'chat_id': CHAT_ID,
    'text': question,
}).encode()

req = urllib.request.Request(url, data=post_data)
try:
    with urllib.request.urlopen(req) as response:
        print(response.read().decode(), end='')
except urllib.error.HTTPError as e:
    print(f"HTTP Error {e.code}: {e.reason}", file=sys.stderr)
    print(e.read().decode(), file=sys.stderr)
except urllib.error.URLError as e:
    print(f"URL Error: {e.reason}", file=sys.stderr)
