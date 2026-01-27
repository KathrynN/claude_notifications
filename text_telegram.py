#!/usr/bin/env python3
import json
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

# Debug: log all hook invocations
with open('/tmp/claude-hook-debug.log', 'a') as debug_log:
    debug_log.write(f"Hook called: {json.dumps(data)[:500]}\n\n")

# Detect hook type based on payload structure
hook_type = data.get('hook_event_name', '')
message = None
keyboard = None  # Inline keyboard for interactive responses

if hook_type == 'Notification':
    # Permission request notification
    notification_type = data.get('notification_type', '')
    notification_message = data.get('message', '')

    if notification_type == 'permission_prompt':
        message = f"🔐 Permission Required\n\n{notification_message}"
        # Permission requests get Yes/No/Always buttons
        keyboard = {
            "inline_keyboard": [
                [
                    {"text": "✅ Yes", "callback_data": "perm:y"},
                    {"text": "❌ No", "callback_data": "perm:n"},
                ],
                [
                    {"text": "✅ Always allow", "callback_data": "perm:a"},
                ]
            ]
        }
    else:
        message = f"📢 {notification_message}"

elif hook_type == 'PreToolUse' or data.get('tool_input'):
    # AskUserQuestion hook
    question_text = data.get('tool_input', {}).get('questions', [{}])[0].get('question', '')
    options = data.get('tool_input', {}).get('questions', [{}])[0].get('options', [])

    if options:
        message_parts = [question_text]
        keyboard_rows = []
        for i, opt in enumerate(options, 1):
            label = opt.get('label', '')
            desc = opt.get('description', '')
            # Add description to message text
            message_parts.append(f"\n{i}. {label}")
            if desc:
                message_parts.append(f"   {desc}")
            # Add button (truncate label if too long)
            btn_label = f"{i}. {label[:30]}" if len(label) > 30 else f"{i}. {label}"
            keyboard_rows.append([{"text": btn_label, "callback_data": f"opt:{i}"}])

        # Add "Other" option for custom text input
        keyboard_rows.append([{"text": "✏️ Other (type custom response)", "callback_data": "opt:other"}])
        keyboard = {"inline_keyboard": keyboard_rows}
        message = "\n".join(message_parts)
    else:
        message = question_text
        # Free-form question - just notify, user types in terminal or replies
        keyboard = {
            "inline_keyboard": [
                [{"text": "✏️ Reply with custom text", "callback_data": "opt:other"}]
            ]
        }

    message = f"❓ Claude is asking:\n\n{message}"

else:
    # Fallback: try to extract any meaningful content
    message = f"📨 Claude notification:\n\n{json.dumps(data, indent=2)[:500]}"

print(f"Sending message to Telegram: {message[:100]}...")

url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
payload = {
    'chat_id': CHAT_ID,
    'text': message,
}
if keyboard:
    payload['reply_markup'] = json.dumps(keyboard)

post_data = urllib.parse.urlencode(payload).encode()

req = urllib.request.Request(url, data=post_data)
try:
    with urllib.request.urlopen(req) as response:
        print(response.read().decode(), end='')
except urllib.error.HTTPError as e:
    print(f"HTTP Error {e.code}: {e.reason}", file=sys.stderr)
    print(e.read().decode(), file=sys.stderr)
except urllib.error.URLError as e:
    print(f"URL Error: {e.reason}", file=sys.stderr)
