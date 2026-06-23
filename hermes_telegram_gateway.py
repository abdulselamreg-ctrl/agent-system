"""
Hermes Telegram Gateway
Bridges Telegram users to the AI agent system via the local proxy (port 4000).
Uses long-polling (getUpdates) — no webhook server required.
"""

import json
import logging
import os
import time
from urllib.request import Request, urlopen, HTTPError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("hermes")


def load_env(path=".env"):
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    except FileNotFoundError:
        log.warning(".env file not found - relying on system environment variables")


load_env()

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
PROXY_URL = os.environ.get("AGENT_PROXY_URL", "http://127.0.0.1:4000")
AGENT_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022")
MAX_HISTORY = int(os.environ.get("HERMES_MAX_HISTORY", "20"))

TELEGRAM_API = "https://api.telegram.org/bot" + TELEGRAM_BOT_TOKEN


def tg_call(method, payload=None):
    url = TELEGRAM_API + "/" + method
    try:
        req = Request(url)
        if payload:
            req.add_header("Content-Type", "application/json")
            req.data = json.dumps(payload).encode("utf-8")
        resp = urlopen(req, timeout=35)
        return json.loads(resp.read().decode("utf-8"))
    except HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:300]
        log.error("Telegram " + method + " HTTP " + str(e.code) + ": " + detail)
        return None
    except Exception as e:
        log.error("Telegram " + method + " error: " + str(e))
        return None


def send_message(chat_id, text):
    for i in range(0, max(len(text), 1), 4096):
        tg_call("sendMessage", {"chat_id": chat_id, "text": text[i:i + 4096]})


def call_agent(messages):
    payload = {
        "model": AGENT_MODEL,
        "max_tokens": 4096,
        "messages": messages,
    }
    try:
        req = Request(PROXY_URL + "/v1/messages")
        req.add_header("Content-Type", "application/json")
        req.add_header("Authorization", "Bearer sk-hermes")
        req.add_header("anthropic-version", "2023-06-01")
        req.data = json.dumps(payload).encode("utf-8")
        resp = urlopen(req, timeout=120)
        result = json.loads(resp.read().decode("utf-8"))
        content = result.get("content", [])
        return "".join(b.get("text", "") for b in content if b.get("type") == "text")
    except HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:300]
        log.error("Agent HTTP " + str(e.code) + ": " + detail)
        return "[Agent error " + str(e.code) + "]"
    except Exception as e:
        log.error("Agent error: " + str(e))
        return "[Agent error: " + str(e) + "]"


# Per-chat conversation history: chat_id -> list of {"role", "content"}
conversations: dict = {}


def handle_update(update):
    message = update.get("message") or update.get("edited_message")
    if not message:
        return
    chat_id = message["chat"]["id"]
    text = message.get("text", "").strip()
    if not text:
        return

    user = message.get("from", {})
    username = user.get("username") or user.get("first_name", "user")
    log.info("Message from " + username + " (" + str(chat_id) + "): " + text[:80])

    if text == "/start":
        send_message(chat_id, "Hello! I'm Hermes, your AI agent gateway.\nSend me any message and I'll route it to the agent system.")
        return
    if text == "/clear":
        conversations.pop(chat_id, None)
        send_message(chat_id, "Conversation cleared.")
        return
    if text == "/help":
        send_message(chat_id, "/start - Welcome message\n/clear - Reset this conversation\n/help - This help text\n\nOtherwise just type — your messages go straight to the AI agent.")
        return

    history = conversations.setdefault(chat_id, [])
    history.append({"role": "user", "content": text})

    # Keep context window bounded
    if len(history) > MAX_HISTORY:
        history[:] = history[-MAX_HISTORY:]

    reply = call_agent(history)
    history.append({"role": "assistant", "content": reply})
    send_message(chat_id, reply)


def main():
    if not TELEGRAM_BOT_TOKEN:
        log.error("TELEGRAM_BOT_TOKEN not set — add it to your .env file.")
        return

    log.info("Hermes Telegram Gateway starting")
    log.info("Agent proxy : " + PROXY_URL)
    log.info("Model       : " + AGENT_MODEL)
    log.info("Max history : " + str(MAX_HISTORY) + " messages")

    # Drop any webhook so long-polling works
    tg_call("deleteWebhook")

    offset = 0
    log.info("Polling for Telegram updates...")

    while True:
        try:
            result = tg_call(
                "getUpdates",
                {"offset": offset, "timeout": 30, "allowed_updates": ["message", "edited_message"]},
            )
            if result and result.get("ok"):
                for update in result.get("result", []):
                    offset = update["update_id"] + 1
                    try:
                        handle_update(update)
                    except Exception as e:
                        log.error("Error handling update " + str(update.get("update_id")) + ": " + str(e))
        except Exception as e:
            log.error("Polling loop error: " + str(e))
            time.sleep(5)


if __name__ == "__main__":
    main()
