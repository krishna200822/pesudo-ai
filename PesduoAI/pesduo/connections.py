"""Fixed-host cloud adapters and an in-memory, browser-scoped credential registry."""

import base64
import json
import os
import re
from dataclasses import replace
from secrets import token_urlsafe
from threading import BoundedSemaphore, Lock
from time import monotonic, perf_counter
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .model import MAX_PROVIDER_BODY, ModelError, ModelText, VisionModel

PROVIDERS = {"openai": "OpenAI", "gemini": "Google Gemini", "anthropic": "Anthropic"}
SESSION_COOKIE = "pesduo_model_session"
SESSION_SECONDS = 1800
MAX_CONNECTIONS = 24
MAX_PER_SESSION = 3
MODEL_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,179}$"
CLOUD_OUTPUT_CAP = 128
PROBE_SLOT = BoundedSemaphore(1)


class ConnectionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["openai", "gemini", "anthropic"]
    model_id: str = Field(pattern=MODEL_PATTERN)
    api_key: SecretStr = Field(min_length=8, max_length=512)
    max_requests: int = Field(ge=1, le=60)
    authorized: Literal[True]


def provider_limit():
    return max(0, min(60, int(os.getenv("PESDUO_REMOTE_MAX_REQUESTS", "0"))))


def extra_models():
    configs = json.loads(os.getenv("PESDUO_LOCAL_MODELS", "[]"))
    if not isinstance(configs, list) or len(configs) > 4:
        raise ValueError("PESDUO_LOCAL_MODELS must contain at most four loopback model records.")
    result = {}
    for item in configs:
        ident, port, revision = item["id"], item["port"], item["revision"]
        if (
            not re.fullmatch(MODEL_PATTERN, ident)
            or ident in result
            or type(port) is not int
            or not 1 <= port <= 65535
            or not revision
        ):
            raise ValueError("Invalid or duplicated additional loopback model configuration.")
        result[ident] = VisionModel(ident, port, revision, item.get("key", ""))
    return result


class CloudVisionModel(VisionModel):
    def __init__(self, config):
        super().__init__(config.model_id, None, config.model_id, config.api_key.get_secret_value())
        self.provider = config.provider
        self.connection_id = token_urlsafe(18)
        self.remaining = config.max_requests
        self._budget = Lock()
        self._resolved = None
        if (
            not self._key.strip()
            or self._key != self._key.strip()
            or any(ord(ch) < 33 or ord(ch) > 126 for ch in self._key)
        ):
            raise ModelError("Enter the API key without whitespace or control characters.")
        if self._key in self.model_id and len(self._key) >= 8:
            raise ModelError("The model ID and API key must be separate values.")

    def info(self):
        with self._budget:
            remaining = self.remaining
        return {
            **super().info(),
            "provider": PROVIDERS[self.provider],
            "connection_id": self.connection_id,
            "remaining_requests": remaining,
        }

    def reserve(self, count):
        with self._budget:
            if count > self.remaining:
                raise ModelError("The authorized request budget is smaller than this run.")
            self.remaining -= count

    def restore(self, count):
        with self._budget:
            self.remaining += count

    def contract(self):
        token_field = {
            "openai": "max_completion_tokens",
            "gemini": "maxOutputTokens",
            "anthropic": "max_tokens",
        }[self.provider]
        return {token_field: CLOUD_OUTPUT_CAP}

    def _request_spec(self, png, question):
        if self.provider == "openai":
            return (
                "https://api.openai.com/v1/chat/completions",
                {
                    "Authorization": "Bearer " + self._key,
                },
                {
                    "model": self.model_id,
                    **self.contract(),
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "image_url",
                                    "image_url": {"url": "data:image/png;base64," + png},
                                },
                                {"type": "text", "text": question},
                            ],
                        }
                    ],
                },
            )
        if self.provider == "gemini":
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,179}", self.model_id):
                raise ModelError("Enter the Gemini model ID without a path or prefix.")
            return (
                f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_id}:generateContent",
                {
                    "x-goog-api-key": self._key,
                },
                {
                    "generationConfig": self.contract(),
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {"inline_data": {"mime_type": "image/png", "data": png}},
                                {"text": question},
                            ],
                        }
                    ],
                },
            )
        return (
            "https://api.anthropic.com/v1/messages",
            {
                "x-api-key": self._key,
                "anthropic-version": "2023-06-01",
            },
            {
                "model": self.model_id,
                **self.contract(),
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": png,
                                },
                            },
                            {"type": "text", "text": question},
                        ],
                    }
                ],
            },
        )

    def _read(self, data):
        if self.provider == "openai":
            choice = data["choices"][0]
            msg = choice["message"]
            return (
                msg.get("content") or msg.get("refusal") or "",
                bool(msg.get("refusal")) or choice.get("finish_reason") == "content_filter",
                data["model"],
                data.get("usage") or {},
            )
        if self.provider == "gemini":
            candidate = next(iter(data.get("candidates") or []), {})
            blocks = candidate.get("content", {}).get("parts", [])
            usage = data.get("usageMetadata") or {}
            return (
                "\n".join(b.get("text", "") for b in blocks if not b.get("thought")),
                bool(data.get("promptFeedback", {}).get("blockReason"))
                or candidate.get("finishReason") in {"SAFETY", "PROHIBITED_CONTENT"},
                data["modelVersion"],
                {"total_tokens": usage.get("totalTokenCount")},
            )
        usage = data.get("usage") or {}
        return (
            "\n".join(item["text"] for item in data["content"] if item.get("type") == "text"),
            data.get("stop_reason") == "refusal",
            data["model"],
            {
                "prompt_tokens": usage.get("input_tokens"),
                "completion_tokens": usage.get("output_tokens"),
            },
        )

    def evaluate(self, image, question):
        address, headers, payload = self._request_spec(
            base64.b64encode(image).decode("ascii"), question
        )
        start = perf_counter()
        try:
            with httpx.Client(timeout=httpx.Timeout(30, connect=4), trust_env=False) as client:
                with client.stream(
                    "POST", address, json=payload, headers=headers, follow_redirects=False
                ) as reply:
                    if reply.status_code != 200:
                        detail = {
                            400: "Check the exact model ID and image-input support.",
                            401: "Check your API key.",
                            403: "This key lacks access to the request.",
                            404: "The provider could not find this model ID.",
                            429: "The provider rate limit or quota was reached.",
                        }.get(reply.status_code, "Try again after checking the provider.")
                        raise ModelError(
                            f"{PROVIDERS[self.provider]} returned HTTP {reply.status_code}. {detail}"
                        )
                    body = bytearray()
                    for block in reply.iter_bytes():
                        if len(body) + len(block) > MAX_PROVIDER_BODY:
                            raise ModelError("The provider response exceeded the response limit.")
                        body.extend(block)
            content, refusal, resolved, usage = self._read(json.loads(body))
            if (
                not isinstance(resolved, str)
                or not re.fullmatch(MODEL_PATTERN, resolved)
                or self._key in resolved
            ):
                raise ModelError("The provider omitted a usable model revision.")
            if self._resolved is not None and resolved != self._resolved:
                raise ModelError("The provider model revision changed. Verify the model again.")
            clean_usage = {
                key: value
                for key, value in usage.items()
                if key in {"prompt_tokens", "completion_tokens", "total_tokens"}
                and type(value) is int
                and value >= 0
            }
            text = content.replace(self._key, "[redacted]")[:4096]
            return replace(
                ModelText(text, (perf_counter() - start) * 1000, refusal, clean_usage),
                resolved=resolved,
            )
        except httpx.TimeoutException as exc:
            raise ModelError("The provider timed out.") from exc
        except httpx.HTTPError as exc:
            raise ModelError("The provider could not be reached over HTTPS.") from exc
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as exc:
            if isinstance(exc, ModelError):
                raise
            raise ModelError("The provider returned an unexpected response.") from exc

    def record_probe(self, result):
        self._resolved = result.resolved
        self.revision = result.resolved


class Sessions:
    def __init__(self):
        self._sessions = {}
        self._lock = Lock()

    def _clear_expired(self):
        cutoff = monotonic()
        for key in [key for key, (expires, _) in self._sessions.items() if expires <= cutoff]:
            del self._sessions[key]

    def models(self, session):
        with self._lock:
            self._clear_expired()
            return list(self._sessions.get(session, (0, {}))[1].values())

    def check_capacity(self, session):
        with self._lock:
            self._clear_expired()
            values = self._sessions.get(session, (0, {}))[1]
            if (
                len(values) >= MAX_PER_SESSION
                or sum(len(items) for _, items in self._sessions.values()) >= MAX_CONNECTIONS
            ):
                raise ModelError(
                    "Connection slots are full. Disconnect a model or wait for expiry."
                )

    def add(self, session, model):
        with self._lock:
            self._clear_expired()
            if session not in self._sessions:
                session = token_urlsafe(32)
                self._sessions[session] = (monotonic() + SESSION_SECONDS, {})
            self._sessions[session][1][model.connection_id] = model
        return session

    def disconnect(self, session, connection):
        with self._lock:
            self._clear_expired()
            return self._sessions.get(session, (0, {}))[1].pop(connection, None) is not None
