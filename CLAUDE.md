# Telegram Notifications for Claude Code

This repo provides bidirectional communication between Claude Code and Telegram. When Claude needs permission or asks a question, it sends a notification to Telegram with interactive buttons. The user can respond via Telegram, and the response is injected back into the Claude session.

## Architecture

```
Claude Code (in tmux) <---> Hooks (Python scripts) <---> Telegram Bot API <---> Telegram App
                                                    <--- telegram_bot.py (listener) ---
```

### Components

| File | Purpose |
|------|---------|
| `save_tool_context.py` | PreToolUse hook - saves tool details to temp file for Notification hook to read |
| `text_telegram.py` | Notification hook - formats and sends messages to Telegram with buttons |
| `telegram_bot.py` | Background bot - listens for button presses and injects responses into tmux |

### Data Flow

1. **Claude requests permission** (e.g., to run a Bash command)
2. `save_tool_context.py` saves tool name/input to `/tmp/claude-last-tool-{session}.json`
3. `text_telegram.py` reads context, formats a nice message, sends to Telegram with buttons
4. User taps a button in Telegram
5. `telegram_bot.py` receives callback, injects keystroke (`y`/`n`/`!`) into tmux session
6. Claude receives the response and continues

## Environment Variables

Required in the shell where Claude runs AND where `telegram_bot.py` runs:

```bash
export TELEGRAM_BOT_TOKEN="your-bot-token"
export TELEGRAM_CHAT_ID="your-chat-id"
export CLAUDE_TMUX_SESSION="claude"  # tmux session name (default: "claude")
```

## Claude Code Hooks Configuration

Add to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "",
        "hooks": [
          "python /path/to/telegram/save_tool_context.py"
        ]
      },
      {
        "matcher": "AskUserQuestion",
        "hooks": [
          "python /path/to/telegram/text_telegram.py"
        ]
      }
    ],
    "Notification": [
      {
        "matcher": "",
        "hooks": [
          "python /path/to/telegram/text_telegram.py"
        ]
      }
    ]
  }
}
```

## Running the Bot

The bot must run in the background to receive button presses:

```bash
# In a separate terminal (or background)
python telegram_bot.py

# Or run in background
nohup python telegram_bot.py > /tmp/telegram_bot.log 2>&1 &
```

## Supported Notifications

### Permission Requests (Yes/No/Always buttons)

| Tool | What's shown |
|------|--------------|
| Bash | Command and description |
| Read | File path |
| Edit | File path with diff (old → new) |
| Write | File path with content preview |
| Other | First 200 chars of tool input |

### AskUserQuestion (Option buttons)

Shows the question with numbered options. Each option becomes a button. Includes an "Other" button for custom text responses.

## Race Condition Handling

When multiple Claude instances run in parallel, each uses a session-specific temp file:
- `/tmp/claude-last-tool-{session}.json`

The `CLAUDE_TMUX_SESSION` env var provides the session name. If not set, defaults to "default".

## Telegram Bot Commands

Send these in the Telegram chat:

| Command | Action |
|---------|--------|
| `/status` | Check bot status and current tmux session |
| `/session <name>` | Change target tmux session |
| `/send <text>` | Send text directly to Claude |
| `/help` | Show help |

Any other text message is sent directly to Claude.

## Debugging

Check the hook debug log:
```bash
tail -f /tmp/claude-hook-debug.log
```

Check last notification payload:
```bash
cat /tmp/claude-notify.json | jq
```

Check tool context:
```bash
cat /tmp/claude-last-tool-{session}.json | jq
```
