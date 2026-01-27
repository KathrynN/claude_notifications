#!/usr/bin/env python3
"""
Telegram Bot for bidirectional Claude Code communication.

This bot listens for button presses and text messages from Telegram,
then injects the responses into a tmux session running Claude Code.

Usage:
    # Start the bot (runs in foreground)
    python telegram_bot.py

    # Run in background
    nohup python telegram_bot.py > /tmp/telegram_bot.log 2>&1 &

Environment variables:
    TELEGRAM_BOT_TOKEN  - Your Telegram bot token (required)
    TELEGRAM_CHAT_ID    - Your chat ID for validation (required)
    CLAUDE_TMUX_SESSION - tmux session name (default: "claude")
"""

import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN')
CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')
TMUX_SESSION = os.environ.get('CLAUDE_TMUX_SESSION', 'claude')

# Track state for "Other" flow - waiting for custom text input
waiting_for_text = False
last_callback_type = None  # 'opt' or 'perm'


def telegram_api(method, params=None):
    """Make a Telegram Bot API request."""
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    if params:
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(url, data=data)
    else:
        req = urllib.request.Request(url)

    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.loads(response.read().decode())
    except Exception as e:
        print(f"API error: {e}", file=sys.stderr)
        return None


def send_message(text):
    """Send a message to the configured chat."""
    return telegram_api('sendMessage', {'chat_id': CHAT_ID, 'text': text})


def answer_callback(callback_query_id, text=None):
    """Answer a callback query (acknowledge button press)."""
    params = {'callback_query_id': callback_query_id}
    if text:
        params['text'] = text
    return telegram_api('answerCallbackQuery', params)


def select_option(option_num):
    """Select an option in Claude's UI using arrow keys.

    Args:
        option_num: The option number (1-indexed)
    """
    try:
        result = subprocess.run(
            ['tmux', 'has-session', '-t', TMUX_SESSION],
            capture_output=True
        )
        if result.returncode != 0:
            print(f"tmux session '{TMUX_SESSION}' not found", file=sys.stderr)
            send_message(f"Error: tmux session '{TMUX_SESSION}' not found.")
            return False

        # Send Down arrow (option_num - 1) times to navigate to the option
        for _ in range(option_num - 1):
            subprocess.run(
                ['tmux', 'send-keys', '-t', TMUX_SESSION, 'Down'],
                check=True
            )

        # Send Enter via paste-buffer (the only way that works with Claude's TUI)
        subprocess.run(
            ['tmux', 'load-buffer', '-'],
            input=b'\r',
            check=True
        )
        subprocess.run(
            ['tmux', 'paste-buffer', '-t', TMUX_SESSION],
            check=True
        )

        print(f"Selected option {option_num}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"tmux error: {e}", file=sys.stderr)
        send_message(f"Error selecting option: {e}")
        return False


def inject_to_tmux(text, send_enter=True):
    """Send keystrokes to the tmux session.

    Args:
        text: The text to send
        send_enter: If True, send Enter after text. If False, just send the keys.
    """
    try:
        # First check if session exists
        result = subprocess.run(
            ['tmux', 'has-session', '-t', TMUX_SESSION],
            capture_output=True
        )
        if result.returncode != 0:
            print(f"tmux session '{TMUX_SESSION}' not found", file=sys.stderr)
            send_message(f"Error: tmux session '{TMUX_SESSION}' not found. Is Claude running in tmux?")
            return False

        # Clear any existing input and send the text
        subprocess.run(
            ['tmux', 'send-keys', '-t', TMUX_SESSION, 'C-u', text],
            check=True
        )

        # Use paste-buffer with a carriage return to submit (send-keys Enter doesn't work with Claude's TUI)
        if send_enter:
            # Load carriage return into tmux buffer and paste it
            load_proc = subprocess.run(
                ['tmux', 'load-buffer', '-'],
                input=b'\r',
                check=True
            )
            subprocess.run(
                ['tmux', 'paste-buffer', '-t', TMUX_SESSION],
                check=True
            )

        print(f"Injected to tmux: {text} (enter={send_enter})")
        return True
    except subprocess.CalledProcessError as e:
        print(f"tmux error: {e}", file=sys.stderr)
        send_message(f"Error injecting to tmux: {e}")
        return False


def handle_callback(callback_query):
    """Handle inline keyboard button presses."""
    global waiting_for_text, last_callback_type

    callback_id = callback_query['id']
    data = callback_query.get('data', '')
    from_user = callback_query.get('from', {}).get('id')

    # Validate chat ID
    if str(from_user) != str(CHAT_ID):
        answer_callback(callback_id, "Unauthorized")
        return

    print(f"Callback received: {data}")

    if data.startswith('perm:'):
        # Permission response
        action = data.split(':')[1]
        if action == 'y':
            inject_to_tmux('y')
            answer_callback(callback_id, "Sent: Yes")
        elif action == 'n':
            inject_to_tmux('n')
            answer_callback(callback_id, "Sent: No")
        elif action == 'a':
            inject_to_tmux('!')
            answer_callback(callback_id, "Sent: Always allow")

    elif data.startswith('opt:'):
        # Option selection
        choice = data.split(':')[1]
        if choice == 'other':
            # User wants to type custom response
            waiting_for_text = True
            last_callback_type = 'opt'
            answer_callback(callback_id, "Send your response as next message")
            send_message("Type your response and send it:")
        else:
            # Numeric option - use arrow keys to navigate
            option_num = int(choice)
            select_option(option_num)
            answer_callback(callback_id, f"Selected option {choice}")


def handle_message(message):
    """Handle text messages (for custom responses)."""
    global waiting_for_text, last_callback_type, TMUX_SESSION

    chat_id = message.get('chat', {}).get('id')
    text = message.get('text', '')

    # Validate chat ID
    if str(chat_id) != str(CHAT_ID):
        return

    print(f"Message received: {text}")

    if waiting_for_text:
        # This is a custom response
        waiting_for_text = False
        inject_to_tmux(text)
        send_message(f"Sent to Claude: {text}")
    else:
        # Direct message without button - could be a response or command
        if text.startswith('/'):
            # Bot commands
            if text == '/status':
                send_message(f"Bot running. tmux session: {TMUX_SESSION}")
            elif text == '/help':
                send_message(
                    "Commands:\n"
                    "/status - Check bot status\n"
                    "/session <name> - Change tmux session\n"
                    "/send <text> - Send text directly to Claude\n"
                    "/help - Show this help"
                )
            elif text.startswith('/session '):
                TMUX_SESSION = text.split(' ', 1)[1].strip()
                send_message(f"tmux session changed to: {TMUX_SESSION}")
            elif text.startswith('/send '):
                response_text = text.split(' ', 1)[1]
                inject_to_tmux(response_text)
                send_message(f"Sent: {response_text}")
        else:
            # Treat as direct response to Claude
            inject_to_tmux(text)
            send_message(f"Sent to Claude: {text}")


def main():
    """Main polling loop."""
    if not BOT_TOKEN or not CHAT_ID:
        print("Error: TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set", file=sys.stderr)
        sys.exit(1)

    print(f"Starting Telegram bot...")
    print(f"  tmux session: {TMUX_SESSION}")
    print(f"  chat ID: {CHAT_ID}")
    print("Listening for updates... (Ctrl+C to stop)")

    offset = None

    while True:
        try:
            params = {'timeout': 30}
            if offset:
                params['offset'] = offset

            result = telegram_api('getUpdates', params)

            if result and result.get('ok'):
                for update in result.get('result', []):
                    offset = update['update_id'] + 1

                    if 'callback_query' in update:
                        handle_callback(update['callback_query'])
                    elif 'message' in update:
                        handle_message(update['message'])

        except KeyboardInterrupt:
            print("\nStopping bot...")
            break
        except Exception as e:
            print(f"Error in main loop: {e}", file=sys.stderr)
            time.sleep(5)


if __name__ == '__main__':
    main()
