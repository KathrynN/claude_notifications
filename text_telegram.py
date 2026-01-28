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

# Debug: log all hook invocations (for troubleshooting)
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
        # Try to read the last tool context for more details
        # Use session name in filename to avoid race conditions between Claude instances
        session = os.environ.get('CLAUDE_TMUX_SESSION', 'default')
        context_file = f'/tmp/claude-last-tool-{session}.json'
        tool_details = ""
        try:
            with open(context_file, 'r') as f:
                tool_ctx = json.load(f)
                tool_name = tool_ctx.get('tool_name', '')

                # Skip AskUserQuestion - it has its own dedicated handler via PreToolUse
                if tool_name == 'AskUserQuestion':
                    sys.exit(0)
                tool_input = tool_ctx.get('tool_input', {})

                if tool_name == 'Bash':
                    cmd = tool_input.get('command', '')
                    desc = tool_input.get('description', '')
                    tool_details = f"\n\nCommand: {cmd[:200]}"
                    if desc:
                        tool_details += f"\n({desc})"
                elif tool_name == 'Read':
                    path = tool_input.get('file_path', '')
                    tool_details = f"\n\nFile: {path}"
                elif tool_name == 'Edit':
                    path = tool_input.get('file_path', '')
                    old_str = tool_input.get('old_string', '')[:150]
                    new_str = tool_input.get('new_string', '')[:150]
                    tool_details = f"\n\nFile: {path}\n\n- {old_str}\n+ {new_str}"
                elif tool_name == 'Write':
                    path = tool_input.get('file_path', '')
                    content = tool_input.get('content', '')[:200]
                    tool_details = f"\n\nFile: {path}\n\nContent:\n{content}..."
                elif tool_input:
                    # Show first 200 chars of input for other tools
                    tool_details = f"\n\n{json.dumps(tool_input)[:200]}"
        except:
            pass

        message = f"🔐 Permission Required\n\n{notification_message}{tool_details}"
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
        # Skip other notification types (like idle_prompt) - don't spam
        import sys
        sys.exit(0)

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
