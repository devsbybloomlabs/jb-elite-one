"""OpenAI and OpenCode providers (P14E). Both speak the OpenAI chat-completions protocol, so one class serves both;
OpenCode is the same class pointed at OpenCode's OpenAI-compatible endpoint (https://opencode.ai/inference/openai/v1).

The platform's message and tool formats are Anthropic's (see provider.py), so this module maps them:
- tool schemas  {name, description, input_schema}  ->  {"type": "function", "function": {name, description, parameters}}
- assistant tool_use blocks   ->  assistant `tool_calls`
- user tool_result blocks     ->  `role: "tool"` messages
- image blocks                ->  `image_url` data URLs (PDFs are skipped; only Claude reads them)
"""

import base64
import json

from app.ai.provider import ProviderError
from app.core.settings_store import get_setting


def to_openai_tools(tools: list[dict]) -> list[dict]:
    return [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                              "parameters": t.get("input_schema") or {"type": "object", "properties": {}}}}
            for t in tools]


def to_openai_messages(system: str, messages: list[dict]) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system}] if system else []
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            out.append({"role": m["role"], "content": content})
            continue
        text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
        if m["role"] == "assistant":
            calls = [{"id": b["id"], "type": "function",
                      "function": {"name": b["name"], "arguments": json.dumps(b.get("input") or {})}}
                     for b in content if b.get("type") == "tool_use"]
            msg: dict = {"role": "assistant", "content": text or None}
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
            continue
        for b in content:  # user turn: tool results become tool messages, the rest stays a user message
            if b.get("type") == "tool_result":
                body = b.get("content")
                out.append({"role": "tool", "tool_call_id": b["tool_use_id"],
                            "content": body if isinstance(body, str) else json.dumps(body, default=str)})
        parts = [{"type": "text", "text": b["text"]} for b in content if b.get("type") == "text"]
        parts += [{"type": "image_url", "image_url": {"url": f"data:{b['source']['media_type']};base64,{b['source']['data']}"}}
                  for b in content if b.get("type") == "image"]
        if parts:
            out.append({"role": "user",
                        "content": parts if len(parts) > 1 or parts[0]["type"] != "text" else parts[0]["text"]})
    return out


def _reason(e) -> str:
    """The provider's own words for a refused call ("Insufficient balance", "Model is unavailable"), kept short."""
    body = getattr(e, "body", None)
    msg = None
    if isinstance(body, dict):
        err = body.get("error", body)
        msg = err.get("message") if isinstance(err, dict) else err
    return str(msg or getattr(e, "message", "") or "no detail")[:200]


class OpenAICompatProvider:
    def __init__(self, *, name: str, api_key: str, base_url: str | None, model: str, model_fast: str,
                 native_schema: bool = True, token_param: str = "max_completion_tokens", client=None,
                 default_headers: dict | None = None):
        self.name = name
        self.model = model
        self.model_fast = model_fast
        self.native_schema = native_schema
        self.token_param = token_param
        if client is None:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=90.0, max_retries=1,
                                 default_headers=default_headers or None)
        self.client = client

    def _model(self, fast: bool) -> str:
        return self.model_fast if fast else self.model

    async def _create(self, *, fast: bool, **kw):
        import openai

        try:
            res = await self.client.chat.completions.create(model=self._model(fast), **{self.token_param: 4000}, **kw)
        except openai.RateLimitError as e:
            raise ProviderError(f"{self.name} is rate limited; try again shortly") from e
        except openai.APIStatusError as e:
            raise ProviderError(f"{self.name} error {e.status_code}: {_reason(e)}") from e
        except openai.APIConnectionError as e:
            raise ProviderError(f"{self.name} unreachable") from e
        if not res.choices:
            raise ProviderError(f"{self.name} returned no answer")
        choice = res.choices[0]
        if choice.finish_reason == "content_filter":
            raise ProviderError("The AI declined this request")
        if choice.finish_reason == "length":
            raise ProviderError("The AI answer was cut off")
        u = res.usage
        usage = {"input_tokens": getattr(u, "prompt_tokens", 0) or 0,
                 "output_tokens": getattr(u, "completion_tokens", 0) or 0}
        return choice, usage, getattr(res, "model", None) or self._model(fast)

    async def complete(self, system: str, prompt: str, *, fast: bool = False, task: str | None = None) -> dict:
        choice, usage, model = await self._create(
            fast=fast, messages=to_openai_messages(system, [{"role": "user", "content": prompt}]))
        return {"text": choice.message.content or "", "usage": usage, "model": model}

    async def structured(self, task: str, system: str, prompt: str, schema: dict, *, fast: bool = False,
                         images: list[dict] | None = None) -> dict:
        content: list | str = prompt
        if images:
            content = [{"type": "image", "source": {"media_type": im["media_type"],
                                                    "data": base64.b64encode(im["data"]).decode()}}
                       for im in images if im["media_type"].startswith("image/")] + [{"type": "text", "text": prompt}]
        if self.native_schema:
            fmt = {"type": "json_schema", "json_schema": {"name": "result", "schema": schema, "strict": False}}
            sys = system
        else:
            fmt = {"type": "json_object"}
            sys = f"{system}\n\nReply with one JSON object only, matching this JSON schema:\n{json.dumps(schema)}"
        choice, usage, model = await self._create(
            fast=fast, response_format=fmt, messages=to_openai_messages(sys, [{"role": "user", "content": content}]))
        try:
            data = json.loads(choice.message.content or "")
        except json.JSONDecodeError as e:
            raise ProviderError("The AI returned malformed data") from e
        return {"data": data, "usage": usage, "model": model}

    async def tool_call(self, task: str, system: str, messages: list[dict], tools: list[dict], *,
                        fast: bool = False) -> dict:
        choice, usage, model = await self._create(
            fast=fast, messages=to_openai_messages(system, messages), tools=to_openai_tools(tools),
            tool_choice="auto", parallel_tool_calls=False)
        calls = choice.message.tool_calls or []
        if calls:
            try:
                args = json.loads(calls[0].function.arguments or "{}")
            except json.JSONDecodeError as e:
                raise ProviderError("The AI returned malformed tool arguments") from e
            return {"tool": calls[0].function.name, "input": args, "id": calls[0].id,
                    "text": choice.message.content or "", "usage": usage, "model": model}
        return {"tool": None, "input": {}, "text": choice.message.content or "", "usage": usage, "model": model}


def build_openai() -> OpenAICompatProvider | None:
    key = get_setting("OPENAI_API_KEY")
    if not key:
        return None
    return OpenAICompatProvider(name="openai", api_key=key, base_url=get_setting("OPENAI_BASE_URL") or None,
                                model=get_setting("OPENAI_MODEL", "gpt-5"),
                                model_fast=get_setting("OPENAI_MODEL_FAST", "gpt-5-mini"))


# OpenCode (pay-as-you-go credits, https://opencode.ai/docs/zen/): chat-completions models live at /inference/openai/v1.
# Its free models only answer OpenCode's own apps, so the defaults are low-cost paid models with tool calling.
OPENCODE_URL = "https://opencode.ai/inference/openai/v1"
OPENCODE_MODEL = "glm-5.3"
OPENCODE_MODEL_FAST = "deepseek-v4.1-flash"
_OPENCODE_OLD_URLS = {"https://opencode.ai/zen/v1", "https://opencode.ai/zen/v1/"}
_OPENCODE_OLD_MODELS = {"qwen3-coder"}  # retired; a value saved from the old form default


def opencode_models() -> dict:
    main = get_setting("OPENCODE_MODEL") or OPENCODE_MODEL
    main = OPENCODE_MODEL if main in _OPENCODE_OLD_MODELS else main
    fast = get_setting("OPENCODE_MODEL_FAST") or (OPENCODE_MODEL_FAST if main == OPENCODE_MODEL else main)
    return {"main": main, "fast": OPENCODE_MODEL_FAST if fast in _OPENCODE_OLD_MODELS else fast}


def build_opencode() -> OpenAICompatProvider | None:
    key = get_setting("OPENCODE_API_KEY")
    if not key:
        return None
    url = (get_setting("OPENCODE_BASE_URL") or OPENCODE_URL).strip()
    m = opencode_models()
    return OpenAICompatProvider(name="opencode", api_key=key.strip(),
                                base_url=OPENCODE_URL if url in _OPENCODE_OLD_URLS else url,
                                model=m["main"], model_fast=m["fast"], native_schema=False, token_param="max_tokens")


OPENROUTER_URL = "https://openrouter.ai/api/v1"


def build_openrouter() -> OpenAICompatProvider | None:
    """OpenRouter speaks the OpenAI protocol. The optional site URL and app name show up in OpenRouter's rankings."""
    key = get_setting("OPENROUTER_API_KEY")
    if not key:
        return None
    headers = {}
    if get_setting("OPENROUTER_SITE_URL"):
        headers["HTTP-Referer"] = get_setting("OPENROUTER_SITE_URL")
    headers["X-Title"] = get_setting("OPENROUTER_APP_NAME", "JB Elite One")
    model = get_setting("OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5")
    return OpenAICompatProvider(name="openrouter", api_key=key, base_url=get_setting("OPENROUTER_BASE_URL", OPENROUTER_URL),
                                model=model, model_fast=get_setting("OPENROUTER_MODEL_FAST", "anthropic/claude-haiku-4.5"),
                                native_schema=False, token_param="max_tokens", default_headers=headers)
