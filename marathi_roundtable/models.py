"""Model clients for the roundtable panel.

Every panel model is called through its official HTTP API with only our prompt:
no tools, no web search, no memory, provider-default sampling. `complete()`
returns the text plus the metadata we log next to every output.
"""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The panel. `slug` is used in file names; `label` is the public byline.
PANEL = {
    "gpt": {"provider": "openai", "model": "gpt-6-astra", "label": "GPT-6 Astra"},
    "gemini": {"provider": "gemini", "model": "gemini-4-argon", "label": "Gemini 4 Argon"},
    "claude": {"provider": "anthropic", "model": "claude-opus-5-5", "label": "Claude Opus 5.5"},
    # Sarvam reasons at length before answering (~11k reasoning tokens even for "2+2", 28.5k of 32k on a
    # 2,500-word story), so reasoning models get a larger output budget; the context window is 128k.
    "sarvam": {"provider": "sarvam", "model": "sarvam-105b", "label": "Sarvam-105B", "min_tokens": 100000},
    # GLM 5.3 through OpenRouter, pinned to Z.ai's own endpoint (no fallback to third-party hosts,
    # most of which serve fp4/fp8 requantised copies). Z.ai allows 131k output tokens.
    "glm": {"provider": "openrouter", "model": "z-ai/glm-5.3", "route": ["z-ai"], "label": "GLM 5.3", "min_tokens": 100000},
}

KEYS = {
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "sarvam": "SARVAM_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "glm": "SARVAM_API_KEY",  # GLM 5.3 via the Sarvam API (beta, enabled per key); unused while OpenRouter serves it
    "openrouter": "OPENROUTER_API_KEY",
}


def load_env(path=None):
    """Minimal .env loader (KEY=VALUE lines); existing environment wins. RT_ENV overrides the path."""
    path = Path(os.environ.get("RT_ENV") or path or ROOT / ".env")
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


# What a failed call records: the HTTP status and a short category, never the provider's response body
# (bodies can echo request text or account details, and failures are saved in transcripts and logs).
ERROR_KIND = {400: "bad request", 401: "not authorised", 402: "out of credits", 403: "forbidden",
              404: "not found", 408: "timeout", 413: "request too large", 429: "rate limited"}


def _error(e):
    if isinstance(e, urllib.error.HTTPError):
        kind = ERROR_KIND.get(e.code) or ("server error" if e.code >= 500 else "error")
        return f"HTTP {e.code} ({kind})"
    if isinstance(e, urllib.error.URLError):
        return f"network error ({type(e.reason).__name__})"
    if isinstance(e, TimeoutError):
        return "timeout"
    return f"client error ({type(e).__name__})"


def _post(url, body, headers, timeout=900):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    for k, v in headers.items():  # credentials are not forwarded if the provider redirects
        req.add_unredirected_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except (urllib.error.URLError, TimeoutError) as e:
        raise RuntimeError(_error(e)) from None


def _openai(model, system, user, max_tokens):
    d = _post(
        "https://api.openai.com/v1/responses",
        {"model": model, "instructions": system, "input": user, "max_output_tokens": max_tokens, "store": False},
        {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
    )
    text = d.get("output_text") or "".join(
        c.get("text", "")
        for o in d.get("output", [])
        if o.get("type") == "message"
        for c in o.get("content", [])
    )
    stop = d.get("status") if d.get("status") != "incomplete" else f"incomplete:{(d.get('incomplete_details') or {}).get('reason')}"
    return text, d.get("model", model), d.get("usage"), stop


def _gemini(model, system, user, max_tokens):
    d = _post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": max_tokens},
        },
        {"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
    )
    cand = d["candidates"][0]
    parts = cand.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    return text, d.get("modelVersion", model), d.get("usageMetadata"), cand.get("finishReason")


def _anthropic(model, system, user, max_tokens):
    d = _post(
        "https://api.anthropic.com/v1/messages",
        {
            "model": model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        },
        {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
    )
    text = "".join(b.get("text", "") for b in d["content"] if b["type"] == "text")
    return text, d.get("model", model), d.get("usage"), d.get("stop_reason")


def _chat_completions(url, key_header, model, system, user, max_tokens):
    d = _post(
        url,
        {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        },
        key_header,
    )
    text = d["choices"][0]["message"].get("content") or ""
    # Reasoning models sometimes inline their thinking; keep only the answer.
    return text.split("</think>")[-1], d.get("model", model), d.get("usage"), d["choices"][0].get("finish_reason")


def _sarvam(model, system, user, max_tokens):
    return _chat_completions(
        "https://api.sarvam.ai/v1/chat/completions",
        {"api-subscription-key": os.environ["SARVAM_API_KEY"]},
        model, system, user, max_tokens,
    )


def _deepseek(model, system, user, max_tokens):
    return _chat_completions(
        "https://api.deepseek.com/chat/completions",
        {"Authorization": f"Bearer {os.environ['DEEPSEEK_API_KEY']}"},
        model, system, user, max_tokens,
    )


def _glm(model, system, user, max_tokens):
    # Z.ai's GLM 5.3 through the Sarvam API (model id "glm5.3"; beta access is granted per key).
    # Reasoning comes back separately from the answer; we keep only the answer.
    return _chat_completions(
        "https://api.sarvam.ai/v1/chat/completions",
        {"api-subscription-key": os.environ.get("SARVAM_GLM_API_KEY") or os.environ["SARVAM_API_KEY"]},
        model, system, user, max_tokens,
    )


def _openrouter(model, system, user, max_tokens, route=None, reasoning=None):
    # route: provider slugs to pin, in order; fallbacks off so the host never changes silently.
    body = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    if route:
        body["provider"] = {"order": route, "allow_fallbacks": False}
    if reasoning:  # cap the thinking so the answer keeps room (used only for logged retries)
        body["reasoning"] = {"max_tokens": reasoning}
    d = _post("https://openrouter.ai/api/v1/chat/completions", body,
              {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"})
    choice = d["choices"][0]
    text = (choice["message"].get("content") or "").split("</think>")[-1]
    # Log the host that actually served it next to the model id, e.g. "z-ai/glm-5.3@Z.AI".
    served = f"{d.get('model', model)}@{d.get('provider', '?')}"
    return text, served, d.get("usage"), choice.get("finish_reason")


CLIENTS = {
    "openai": _openai,
    "gemini": _gemini,
    "anthropic": _anthropic,
    "sarvam": _sarvam,
    "deepseek": _deepseek,
    "glm": _glm,
    "openrouter": _openrouter,
}


def complete(slug, system, user, max_tokens=32000, attempts=3, reasoning=None):
    """Call one panel model. Returns (text, meta). Retries transient failures."""
    spec = PANEL[slug]
    last_error = None
    for attempt in range(1, attempts + 1):
        started = time.time()
        try:
            budget = max(max_tokens, spec.get("min_tokens", 0))
            kw = {"route": spec["route"]} if "route" in spec else {}
            if reasoning and spec["provider"] == "openrouter":
                kw["reasoning"] = reasoning
            text, served_model, usage, stop = CLIENTS[spec["provider"]](
                spec["model"], system, user, budget, **kw
            )
            if text.strip():
                return text.strip(), {
                    "slug": slug,
                    "label": spec["label"],
                    "provider": spec["provider"],
                    "requested_model": spec["model"],
                    "served_model": served_model,
                    "usage": usage,
                    "max_tokens": budget,
                    **({"reasoning_cap": kw["reasoning"]} if "reasoning" in kw else {}),
                    "stop_reason": stop,
                    "seconds": round(time.time() - started, 1),
                    "attempt": attempt,
                    "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                }
            last_error = "empty response"
        except RuntimeError as e:  # from _post: status and category only
            last_error = str(e)
        except Exception as e:  # malformed reply etc.: record the type, not the content
            last_error = f"client error ({type(e).__name__})"
        time.sleep(10 * attempt)
    raise RuntimeError(f"{slug}: {last_error}")


def available():
    """Panel slugs whose API key is present."""
    return [s for s, spec in PANEL.items() if os.environ.get(KEYS[spec["provider"]])]
