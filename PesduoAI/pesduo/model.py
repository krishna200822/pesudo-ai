import base64
import io
import json
import os
import re
from dataclasses import dataclass
from threading import Lock
from time import perf_counter

import httpx
from PIL import Image, ImageDraw

from .store import now

PROMPT_VERSION = "image-question-1"
PARAMETERS = {"temperature": 0, "seed": 42, "max_tokens": 48}
MAX_PROVIDER_BODY = 256 * 1024


class ModelError(ValueError):
    pass


@dataclass(frozen=True)
class ModelText:
    text: str
    latency_ms: float
    refusal: bool
    usage: dict
    resolved: str | None = None


class VisionModel:
    """Operator-configured loopback OpenAI-compatible image inference."""

    def __init__(self, model_id, port, revision, key):
        self.model_id = model_id
        self.port = port
        self.revision = revision
        self._key = key
        self._proof = None
        self._lock = Lock()

    @classmethod
    def from_env(cls):
        model = os.getenv("PESDUO_MODEL_ID", "").strip()
        if not model:
            return None
        port = int(os.getenv("PESDUO_MODEL_PORT", "8081"))
        revision = os.getenv("PESDUO_MODEL_REVISION", "").strip()
        if not (1 <= port <= 65535) or not revision:
            raise ValueError("Set a valid PESDUO_MODEL_PORT and PESDUO_MODEL_REVISION.")
        return cls(model, port, revision, os.getenv("PESDUO_MODEL_KEY", ""))

    def info(self):
        return {
            "id": self.model_id,
            "revision": self.revision,
            "provider": "Local OpenAI-compatible",
            "status": "verified" if self._proof is not None else "unverified",
            "verification": self._proof,
        }

    def verify(self):
        with self._lock:
            self._proof = None
            image = Image.new("RGB", (192, 192), "#e9e9e9")
            ImageDraw.Draw(image).rectangle((32, 32, 159, 159), fill="#034dff")
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            result = self.evaluate(
                buffer.getvalue(), "What color is the square? Reply with one color word."
            )
            if result.refusal or not re.search(r"\bblue\b", result.text, flags=re.IGNORECASE):
                raise ModelError(
                    "The model did not correctly identify the blue square in the image probe."
                )
            if result.resolved:
                self.record_probe(result)
            self._proof = {"checked_at": now(), "latency_ms": result.latency_ms}
            return self.info()

    def record_probe(self, result):
        """Provider adapters can persist the revision attested in a successful probe."""

    def contract(self):
        return PARAMETERS.copy()

    def evaluate(self, image, question):
        image_data = base64.b64encode(image).decode("ascii")
        payload = {
            **PARAMETERS,
            "model": self.model_id,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image_data}"},
                        },
                        {"type": "text", "text": question},
                    ],
                }
            ],
        }
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        started = perf_counter()
        try:
            with httpx.Client(timeout=httpx.Timeout(45, connect=4), trust_env=False) as client:
                with client.stream(
                    "POST",
                    f"http://127.0.0.1:{self.port}/v1/chat/completions",
                    json=payload,
                    headers=headers,
                    follow_redirects=False,
                ) as response:
                    if response.status_code != 200:
                        raise ModelError(
                            f"The local vision server returned HTTP {response.status_code}."
                        )
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        if len(body) + len(chunk) > MAX_PROVIDER_BODY:
                            raise ModelError(
                                "The local vision server response exceeded the size limit."
                            )
                        body.extend(chunk)
            result = json.loads(body)
            choice = result["choices"][0]
            message = choice["message"]
            if result.get("model") != self.model_id:
                raise ModelError(
                    "The server returned a model identifier different from the configured ID."
                )
            content = message.get("content")
            if content is not None and not isinstance(content, str):
                raise TypeError("Expected text")
            raw_usage = result.get("usage") or {}
            usage = {
                name: raw_usage[name]
                for name in ("prompt_tokens", "completion_tokens", "total_tokens")
                if type(raw_usage.get(name)) is int and raw_usage[name] >= 0
            }
            if not content and not message.get("refusal"):
                if choice.get("finish_reason") == "content_filter":
                    return ModelText("", (perf_counter() - started) * 1000, True, usage)
                return ModelText("", (perf_counter() - started) * 1000, False, usage)
            return ModelText(
                (content or str(message.get("refusal", "")))[:4096],
                (perf_counter() - started) * 1000,
                bool(message.get("refusal")),
                usage,
            )
        except (httpx.TimeoutException, TimeoutError) as exc:
            raise ModelError("The local vision model timed out.") from exc
        except httpx.HTTPError as exc:
            raise ModelError("Could not reach the local vision server.") from exc
        except (KeyError, IndexError, TypeError, AttributeError, json.JSONDecodeError) as exc:
            raise ModelError("The local vision server returned an unexpected response.") from exc
