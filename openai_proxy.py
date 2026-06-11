"""
Unified proxy on port 4000:
  - /v1/messages          (Anthropic format)  -> for Claude Code
  - /v1/chat/completions  (OpenAI format)     -> for OpenCode / Kilo / anything OpenAI-compatible
Routing:
  - model "deepseek-v4"  -> DeepSeek (deepseek-chat)
  - model "gpt-oss-120b" -> NVIDIA NIM (openai/gpt-oss-120b)
  - Anthropic requests   -> DeepSeek primary, NVIDIA fallback (unchanged behavior)
"""

import json
import logging
import os
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.request import Request, urlopen, HTTPError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("proxy")


def load_env(path=".env"):
    """Minimal .env loader - no dependencies needed. Real env vars take priority."""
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


NVIDIA_API_KEY = os.environ.get("NVIDIA_NIM_API_KEY", "")
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"

PRIMARY_MODEL = "deepseek-chat"
FALLBACK_MODEL = "openai/gpt-oss-120b"
FALLBACK_CODES = [429, 500, 502, 503, 504]
CLAUDE_MODEL_NAME = "claude-3-5-sonnet-20241022"

# OpenAI-endpoint routing table:
# requested model name -> (base_url, api_key, upstream model id, label)
OPENAI_ROUTES = {
    "deepseek-v4":           (DEEPSEEK_BASE_URL, DEEPSEEK_API_KEY, "deepseek-chat", "DeepSeek"),
    "deepseek-chat":         (DEEPSEEK_BASE_URL, DEEPSEEK_API_KEY, "deepseek-chat", "DeepSeek"),
    "gpt-oss-120b":          (NVIDIA_BASE_URL, NVIDIA_API_KEY, "openai/gpt-oss-120b", "NVIDIA"),
    "openai/gpt-oss-120b":   (NVIDIA_BASE_URL, NVIDIA_API_KEY, "openai/gpt-oss-120b", "NVIDIA"),
}


def _convert_anthropic_tool_to_openai(tool):
    """Convert one Anthropic tool definition to OpenAI format."""
    return {
        "type": "function",
        "function": {
            "name": tool.get("name", ""),
            "description": tool.get("description", ""),
            "parameters": tool.get("input_schema", {"type": "object", "properties": {}})
        }
    }


def convert_to_openai(data):
    messages = []
    system = data.get("system", "")
    if system and isinstance(system, str):
        messages.append({"role": "system", "content": system})

    openai_tools = None
    anthropic_tools = data.get("tools", [])
    if anthropic_tools:
        openai_tools = [_convert_anthropic_tool_to_openai(t) for t in anthropic_tools]

    for msg in data.get("messages", []):
        role = msg.get("role", "user")
        content = msg.get("content", "")

        if isinstance(content, str):
            messages.append({"role": role, "content": content})
        elif isinstance(content, list):
            text_parts = []
            tool_calls = []
            tool_results = []

            for block in content:
                block_type = block.get("type", "")
                if block_type == "text":
                    text_parts.append(block.get("text", ""))
                elif block_type == "tool_use":
                    tool_calls.append({
                        "id": block.get("id", ""),
                        "type": "function",
                        "function": {
                            "name": block.get("name", ""),
                            "arguments": json.dumps(block.get("input", {}))
                        }
                    })
                elif block_type == "tool_result":
                    tr = {
                        "tool_call_id": block.get("tool_use_id", ""),
                        "content": block.get("content", "")
                    }
                    if isinstance(tr["content"], list):
                        tr["content"] = "".join(
                            b.get("text", "") for b in tr["content"] if b.get("type") == "text"
                        )
                    tool_results.append(tr)

            if role == "assistant" and tool_calls:
                assistant_msg = {"role": "assistant", "content": "\n".join(text_parts) if text_parts else None}
                assistant_msg["tool_calls"] = tool_calls
                messages.append(assistant_msg)
            elif tool_results and role == "user":
                for tr in tool_results:
                    messages.append({"role": "tool", "tool_call_id": tr["tool_call_id"], "content": tr["content"]})
                if text_parts:
                    messages.append({"role": "user", "content": "\n".join(text_parts)})
            else:
                messages.append({"role": role, "content": "\n".join(text_parts)})

    result = {"model": PRIMARY_MODEL, "messages": messages}
    if openai_tools:
        result["tools"] = openai_tools
        result["tool_choice"] = "auto"
    if "max_tokens" in data:
        result["max_tokens"] = data["max_tokens"]
    if "temperature" in data:
        result["temperature"] = data["temperature"]
    if "top_p" in data:
        result["top_p"] = data["top_p"]
    return result


def convert_to_anthropic(resp, model_name):
    choice = resp.get("choices", [{}])[0]
    message = choice.get("message", {})
    text = message.get("content", "")
    content = []

    if text:
        content.append({"type": "text", "text": text})

    for i, tc in enumerate(message.get("tool_calls", [])):
        fn = tc.get("function", {})
        raw_args = fn.get("arguments", "{}")
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
        except (json.JSONDecodeError, TypeError):
            args = {}
        content.append({
            "type": "tool_use",
            "id": tc.get("id", "toolu_" + str(i).zfill(5)),
            "name": fn.get("name", ""),
            "input": args
        })

    finish = choice.get("finish_reason", "stop")
    if finish in ("tool_calls", "function_call"):
        stop_reason = "tool_use"
    elif finish == "length":
        stop_reason = "max_tokens"
    else:
        stop_reason = "end_turn"

    usage = resp.get("usage", {})
    input_tokens = usage.get("prompt_tokens", 0)
    if "prompt_tokens_details" in usage:
        input_tokens = usage["prompt_tokens_details"].get("cached_tokens", input_tokens)

    return {
        "id": "msg_" + str(int(time.time() * 1000)),
        "type": "message",
        "role": "assistant",
        "content": content,
        "model": model_name,
        "stop_reason": stop_reason,
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": usage.get("completion_tokens", 0)
        }
    }


def call_api(url, api_key, payload, label):
    try:
        req = Request(url)
        req.add_header("Content-Type", "application/json")
        req.add_header("Authorization", "Bearer " + api_key)
        req.data = json.dumps(payload).encode("utf-8")
        req.method = "POST"
        resp = urlopen(req, timeout=300)
        result = json.loads(resp.read().decode("utf-8"))
        tokens = result.get("usage", {}).get("total_tokens", 0)
        log.info(label + " success - " + str(tokens) + " tokens")
        return True, 200, result
    except HTTPError as e:
        try:
            detail = e.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            detail = ""
        log.error(label + " HTTP " + str(e.code) + " " + detail)
        return False, e.code, "HTTP " + str(e.code) + ": " + detail
    except Exception as e:
        log.error(label + " error: " + str(e))
        return False, 502, str(e)


def call_with_fallback(payload):
    """Anthropic path: DeepSeek primary, NVIDIA fallback."""
    url1 = DEEPSEEK_BASE_URL + "/chat/completions"
    ok, status, result = call_api(url1, DEEPSEEK_API_KEY, payload, "DeepSeek")
    if ok:
        return True, 200, result

    if status in FALLBACK_CODES:
        log.warning("DeepSeek failed, trying NVIDIA")
        payload["model"] = FALLBACK_MODEL
        url2 = NVIDIA_BASE_URL + "/chat/completions"
        return call_api(url2, NVIDIA_API_KEY, payload, "NVIDIA")

    return False, status, result


class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    """Handle concurrent requests (OpenCode + Claude Code at the same time)."""
    daemon_threads = True


class ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/health", "/v1/health"):
            self.send_json(200, {"status": "ok", "primary": PRIMARY_MODEL, "fallback": FALLBACK_MODEL})
        elif path == "/v1/models":
            now = int(time.time())
            self.send_json(200, {
                "object": "list",
                "data": [
                    {"id": "deepseek-v4", "object": "model", "created": now, "owned_by": "deepseek"},
                    {"id": "gpt-oss-120b", "object": "model", "created": now, "owned_by": "nvidia"},
{"id": PRIMARY_MODEL, "object": "model", "created": now, "owned_by": "deepseek"},
                    {"id": CLAUDE_MODEL_NAME, "object": "model", "created": now, "owned_by": "anthropic"},
                ]
            })
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        try:
            data = json.loads(body)
        except Exception:
            self.send_json(400, {"error": "invalid json"})
            return

        path = self.path.split("?")[0]
        if path.startswith("/v1/v1"):
            path = path[len("/v1"):]

        if path == "/v1/messages":
            self.handle_anthropic(data)
        elif path == "/v1/chat/completions":
            self.handle_openai(data)
        else:
            self.send_json(404, {"error": "not found"})

    # ---------- Anthropic format (Claude Code) ----------

    def handle_anthropic(self, data):
        model = data.get("model", CLAUDE_MODEL_NAME)
        payload = convert_to_openai(data)
        log.info("Anthropic request - " + str(len(payload["messages"])) + " messages")
        ok, status, result = call_with_fallback(payload)

        if ok:
            self.send_json(200, convert_to_anthropic(result, model))
        else:
            self.send_json(status or 502, {
                "type": "error",
                "error": {"type": "api_error", "message": str(result)}
            })

    # ---------- OpenAI format (OpenCode / Kilo / etc.) ----------

    def handle_openai(self, data):
        requested = data.get("model", PRIMARY_MODEL)
        key = requested.split("/")[-1]  # strip prefixes like "litellm/"
        base_url, api_key, upstream_model, label = OPENAI_ROUTES.get(
            key, (DEEPSEEK_BASE_URL, DEEPSEEK_API_KEY, PRIMARY_MODEL, "DeepSeek")
        )
        data["model"] = upstream_model
        # Clamp bad max_tokens from clients
        mt = data.get("max_tokens")
        if isinstance(mt, int) and mt < 1:
            data.pop("max_tokens", None)
        url = base_url + "/chat/completions"
        log.info("OpenAI request - model " + requested + " -> " + label)

        if data.get("stream"):
            self.stream_passthrough(url, api_key, data, label)
            return

        ok, status, result = call_api(url, api_key, data, label)

        # Fallback only when routed to DeepSeek and error is retriable
        if not ok and label == "DeepSeek" and status in FALLBACK_CODES:
            log.warning("DeepSeek failed, trying NVIDIA")
            data["model"] = FALLBACK_MODEL
            ok, status, result = call_api(NVIDIA_BASE_URL + "/chat/completions", NVIDIA_API_KEY, data, "NVIDIA")

        if ok:
            self.send_json(200, result)
        else:
            self.send_json(status or 502, {
                "error": {"message": str(result), "type": "api_error"}
            })

    def stream_passthrough(self, url, api_key, payload, label):
        """Relay SSE stream from upstream to client unchanged."""
        try:
            req = Request(url)
            req.add_header("Content-Type", "application/json")
            req.add_header("Authorization", "Bearer " + api_key)
            req.add_header("Accept", "text/event-stream")
            req.data = json.dumps(payload).encode("utf-8")
            req.method = "POST"
            upstream = urlopen(req, timeout=300)
        except HTTPError as e:
            try:
                detail = e.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                detail = ""
            log.error(label + " stream HTTP " + str(e.code) + " " + detail)
            self.send_json(e.code, {"error": {"message": detail or ("HTTP " + str(e.code)), "type": "api_error"}})
            return
        except Exception as e:
            log.error(label + " stream error: " + str(e))
            self.send_json(502, {"error": {"message": str(e), "type": "api_error"}})
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            while True:
                chunk = upstream.read(1024)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
            log.info(label + " stream complete")
        except Exception as e:
            log.error(label + " stream interrupted: " + str(e))
        finally:
            try:
                upstream.close()
            except Exception:
                pass
            self.close_connection = True

    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        log.info(format % args)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 4000), ProxyHandler)
    log.info("Proxy on http://127.0.0.1:4000")
    log.info("Anthropic endpoint: /v1/messages  (Claude Code)")
    log.info("OpenAI endpoint:    /v1/chat/completions  (OpenCode/Kilo)")
    log.info("Routes: deepseek-v4 -> DeepSeek | gpt-oss-120b -> NVIDIA NIM")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Shutting down")
        server.server_close()
