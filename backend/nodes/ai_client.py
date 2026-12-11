from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any, Callable

import httpx

AiEventCallback = Callable[[dict[str, Any]], None]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_json(text: str) -> Any:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            return json.loads(cleaned[start : end + 1])
        start = cleaned.find("[")
        end = cleaned.rfind("]")
        if start >= 0 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise


def _timeout_value(timeout: float | None) -> Any:
    if timeout is None or timeout <= 0:
        return None
    return timeout


def _emit(on_event: AiEventCallback | None, started: float, **event: Any) -> None:
    if not on_event:
        return
    payload = {
        "ts": now_iso(),
        "elapsedMs": int((time.monotonic() - started) * 1000),
        **event,
    }
    try:
        on_event(payload)
    except Exception:  # noqa: BLE001
        pass


async def chat_completion(
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float = 0.2,
    json_mode: bool = False,
    timeout: float = 90,
    stream: bool = False,
    on_event: AiEventCallback | None = None,
) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    started = time.monotonic()
    emit = lambda **event: _emit(on_event, started, **event)  # noqa: E731
    use_stream = bool(stream and on_event)
    if use_stream:
        payload["stream"] = True

    timeout_value = _timeout_value(timeout)
    emit(stage="request", kind="status", text=f"POST {url} (model={model})")

    if not use_stream:
        async with httpx.AsyncClient(timeout=timeout_value) as client:
            response = await client.post(url, headers=headers, json=payload)
            if response.status_code >= 400:
                raise ValueError(
                    f"LLM request failed ({response.status_code}): {response.text[:800]}"
                )
            data = response.json()
        emit(stage="response", kind="done", text=f"{response.status_code}")
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as error:
            raise ValueError(f"Unexpected LLM response: {str(data)[:500]}") from error

    chunks: list[str] = []
    async with httpx.AsyncClient(timeout=timeout_value) as client:
        async with client.stream("POST", url, headers=headers, json=payload) as response:
            if response.status_code >= 400:
                body = (await response.aread()).decode("utf-8", "replace")
                raise ValueError(f"LLM request failed ({response.status_code}): {body[:800]}")
            emit(stage="streaming", kind="status", text="stream opened")
            async for line in response.aiter_lines():
                if not line:
                    continue
                if line.startswith("data:"):
                    line = line[5:].strip()
                if not line or line == "[DONE]":
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                choices = event.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                text = delta.get("content")
                if isinstance(text, str) and text:
                    chunks.append(text)
                    emit(stage="streaming", kind="text", text=text)
    emit(stage="done", kind="done", text=f"{len(chunks)} chunk(s)")
    return "".join(chunks)


async def chat_json(
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float = 0.2,
    timeout: float = 90,
    stream: bool = False,
    on_event: AiEventCallback | None = None,
) -> Any:
    content = await chat_completion(
        base_url=base_url,
        api_key=api_key,
        model=model,
        messages=messages,
        temperature=temperature,
        json_mode=True,
        timeout=timeout,
        stream=stream,
        on_event=on_event,
    )
    return _extract_json(content)
