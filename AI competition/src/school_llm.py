"""Structured JSON mapper for Chat Completions and Anthropic Messages endpoints."""
import json
import os

import httpx


def suggest(request, cfg, *, transport=None):
    content = json.dumps(request, ensure_ascii=False)
    protocol = cfg["protocol"]
    headers = {}
    secret = os.environ[cfg["api_key_env"]] if cfg.get("api_key_env") else None
    endpoint = httpx.URL(cfg["endpoint"])
    if endpoint.scheme != "https" and not (endpoint.scheme == "http" and endpoint.host in {"localhost","127.0.0.1","::1"}):
        raise ValueError("Use HTTPS or local loopback")
    body = {"model": cfg["model"], "messages": [{"role": "user", "content": content}]}
    if protocol == "chat_completions":
        if secret:
            headers["Authorization"] = f"Bearer {secret}"
    elif protocol == "anthropic_messages":
        headers["anthropic-version"] = "2023-06-01"
        if secret:
            headers["x-api-key"] = secret
        body["max_tokens"] = 2048
    else:
        raise ValueError("Unknown LLM protocol")
    with httpx.Client(transport=transport, timeout=cfg.get("timeout_seconds", 60)) as client:
        response = client.post(endpoint, headers=headers, json=body)
        response.raise_for_status()
        data = response.json()
    if protocol == "chat_completions":
        return json.loads(data["choices"][0]["message"]["content"])
    return json.loads("".join(block["text"] for block in data["content"] if block["type"] == "text"))
