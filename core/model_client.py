"""DashScope-compatible OpenAI chat-model client."""

from __future__ import annotations

import logging
import re
import time

from openai import OpenAI

log = logging.getLogger("model-client")


class DashScopeModelClient:
    """Thin wrapper around the OpenAI SDK for DashScope-compatible endpoints."""

    def __init__(
        self,
        model: str,
        api_key: str | None,
        base_url: str,
        temperature: float,
        top_p: float,
        timeout: int,
        enable_thinking: bool = True,
        client=None,
    ):
        self.model = model
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.top_p = top_p
        self.timeout = timeout
        self.enable_thinking = enable_thinking

        if client is not None:
            self.client = client
            return
        if OpenAI is None:
            raise RuntimeError(
                "The `openai` package is required. Install it with `pip install openai`."
            )
        if not self.api_key:
            raise RuntimeError(
                "DashScope API key is missing. Set `DASHSCOPE_API_KEY` or pass `--api-key`."
            )
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout,
        )
        log.info("[init] model=%s base_url=%s timeout=%d thinking=%s",
                 self.model, self.base_url, self.timeout, self.enable_thinking)

    def complete(self, messages: list[dict[str, str]], max_new_tokens: int) -> tuple[str, dict]:
        """Send a chat-completion request and return (text_content, usage_dict)."""
        total_chars = sum(len(m.get("content", "")) for m in messages)
        log.info("[complete] Sending request: %d messages, ~%d chars, max_tokens=%d",
                 len(messages), total_chars, max_new_tokens)

        extra_body = {}
        if self.enable_thinking:
            extra_body["enable_thinking"] = True

        t0 = time.time()
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                top_p=self.top_p,
                max_tokens=max_new_tokens,
                extra_body=extra_body if extra_body else None,
            )
        except Exception as exc:
            elapsed = time.time() - t0
            log.error("[complete] API call FAILED after %.1fs: %s", elapsed, exc)
            status_code = getattr(exc, 'status_code', None)
            detail = DashScopeModelClient._classify_error(exc, status_code, self.model, self.base_url)
            raise RuntimeError(detail) from exc

        elapsed = time.time() - t0
        log.info("[complete] API call succeeded after %.1fs", elapsed)

        usage = self._extract_usage(response)
        log.info("[complete] Usage: %s", usage)

        try:
            content = response.choices[0].message.content
            log.info("[complete] Response length: %d chars", len(content) if content else 0)
        except Exception:
            log.warning("[complete] Could not extract content from response")
            return "", usage
        text = self._extract_content(content)
        return text, usage

    def stream(self, messages: list[dict[str, str]], max_new_tokens: int):
        """Streaming chat-completion. Yields (reasoning_content, content) per chunk.
        The last yielded item is ('__usage__', usage_dict) for token statistics."""
        total_chars = sum(len(m.get("content", "")) for m in messages)
        log.info("[stream] Sending request: %d messages, ~%d chars, max_tokens=%d",
                 len(messages), total_chars, max_new_tokens)

        extra_body = {}
        if self.enable_thinking:
            extra_body["enable_thinking"] = True

        t0 = time.time()
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                top_p=self.top_p,
                max_tokens=max_new_tokens,
                extra_body=extra_body if extra_body else None,
                stream=True,
            )
        except Exception as exc:
            elapsed = time.time() - t0
            log.error("[stream] API call FAILED after %.1fs: %s", elapsed, exc)
            status_code = getattr(exc, 'status_code', None)
            detail = DashScopeModelClient._classify_error(exc, status_code, self.model, self.base_url)
            raise RuntimeError(detail) from exc

        usage = {}
        reasoning_chars = 0
        content_chars = 0

        try:
            for chunk in response:
                # Some providers put usage in the last chunk (no choices)
                if hasattr(chunk, 'usage') and chunk.usage is not None:
                    usage = self._extract_usage(chunk)
                    continue
                if not chunk.choices:
                    # Check for error in chunk (some providers include error info)
                    if hasattr(chunk, 'error') and chunk.error:
                        err = chunk.error
                        err_msg = getattr(err, 'message', str(err))
                        err_code = getattr(err, 'code', '')
                        raise RuntimeError(
                            f"模型 API 返回错误 [{err_code}]: {err_msg}\n"
                            f"模型: {self.model}\n"
                            f"请检查模型名称是否正确，或联系 Provider 确认该模型是否可用。"
                        )
                    continue
                delta = chunk.choices[0].delta
                # Check for error in choice (some providers put error here)
                if hasattr(delta, 'error') and delta.error:
                    err = delta.error
                    err_msg = getattr(err, 'message', str(err))
                    raise RuntimeError(
                        f"模型 API 返回错误: {err_msg}\n"
                        f"模型: {self.model}\n"
                        f"请检查模型名称是否正确。"
                    )
                reasoning = getattr(delta, 'reasoning_content', None)
                content = getattr(delta, 'content', None)
                if reasoning:
                    reasoning_chars += len(reasoning)
                if content:
                    content_chars += len(content)
                if reasoning or content:
                    yield (reasoning, content)
        except RuntimeError:
            raise
        except Exception as exc:
            elapsed = time.time() - t0
            log.error("[stream] Iteration FAILED after %.1fs: %s", elapsed, exc)
            # Extract useful info from OpenAI API errors
            status_code = getattr(exc, 'status_code', None)
            body = getattr(exc, 'body', None)
            err_message = str(exc)
            if status_code:
                if status_code == 401:
                    err_message = (
                        f"API Key 无效或已过期 (HTTP 401)\n"
                        f"模型: {self.model}\n"
                        f"请在设置中更新 API Key。"
                    )
                elif status_code == 404:
                    err_message = (
                        f"模型不存在 (HTTP 404)\n"
                        f"模型: {self.model}\n"
                        f"请检查模型名称是否正确，注意格式通常为 'provider/model-name'。"
                    )
                elif status_code == 429:
                    err_message = (
                        f"请求频率超限 (HTTP 429)\n"
                        f"模型: {self.model}\n"
                        f"请稍后再试。"
                    )
                elif status_code >= 500:
                    err_message = (
                        f"服务端错误 (HTTP {status_code})\n"
                        f"模型: {self.model}\n"
                        f"Provider 服务端异常，请稍后再试。"
                    )
                else:
                    err_message = (
                        f"API 请求失败 (HTTP {status_code})\n"
                        f"模型: {self.model}\n"
                        f"详情: {exc}"
                    )
            raise RuntimeError(err_message) from exc

        elapsed = time.time() - t0
        log.info("[stream] Completed in %.1fs, reasoning=%d chars, content=%d chars",
                 elapsed, reasoning_chars, content_chars)
        yield ('__usage__', usage)

    @staticmethod
    def _classify_error(exc: Exception, status_code, model: str, base_url: str) -> str:
        err_str = str(exc)
        fold = "\n<<<原始报错>>>\n" + err_str[:800] + "\n<<<原始报错结束>>>"

        # If status_code is None, try to extract from error string
        if status_code is None:
            m = re.search(r"(?:status[=:\s]*|Error code:\s*)(\d{3})", err_str, re.I)
            if m:
                status_code = int(m.group(1))

        # Detect doubled chat/completions path (common base_url misconfig)
        if "/chat/completions/chat/completions" in err_str or "/chat/completions/chat/completions" in base_url:
            return (
                "Base URL 配置错误：路径重复。\n"
                "当前 Base URL 末尾可能已包含 /chat/completions，导致请求路径变成 .../chat/completions/chat/completions。\n"
                "Base URL: " + base_url + "\n"
                "请修改 Base URL，去掉末尾的 /chat/completions，只保留到 /v1 或 /compatible-mode/v1 层级。\n"
                "\n" + fold
            )

        if status_code == 401:
            return (
                "API Key 无效或已过期 (HTTP 401)。\n"
                "模型: " + model + "\n"
                "请按以下步骤排查:\n"
                "  1. 打开设置 → 检查 API Key 是否正确\n"
                "  2. 确认 Key 未过期/未删除\n"
                "  3. 如果刚创建 Key，等待几分钟生效\n"
                "\n" + fold
            )
        if status_code == 403:
            return (
                "访问被拒绝 (HTTP 403)。\n"
                "模型: " + model + "\n"
                "可能原因: API Key 无权限访问该模型，或账户欠费/未开通该模型。\n"
                "请检查 Provider 后台的模型权限和账户余额。\n"
                "\n" + fold
            )
        if status_code == 404:
            return (
                "请求的资源不存在 (HTTP 404)。\n"
                "模型名: " + model + "\n"
                "Base URL: " + base_url + "\n"
                "可能原因:\n"
                "  1. 模型名拼写错误（注意大小写和连字符）\n"
                "  2. 该 Provider 不提供此模型\n"
                "  3. Base URL 指向了错误的服务端点——检查是否多写了 /chat/completions 等路径\n"
                "  4. Base URL 末尾不要带斜杠以外的路径\n"
                "\n" + fold
            )
        if status_code == 429:
            return (
                "请求频率超限 (HTTP 429)。\n"
                "模型: " + model + "\n"
                "Provider 限制了调用频率，请等待 1-2 分钟后重试。\n"
                "如果频繁出现，考虑升级套餐或切换模型。\n"
                "\n" + fold
            )
        if status_code and status_code >= 500:
            return (
                "Provider 服务端异常 (HTTP " + str(status_code) + ")。\n"
                "模型: " + model + "\n"
                "Base URL: " + base_url + "\n"
                "这不是你的问题——服务器暂时故障。\n"
                "  1. 等待 1-2 分钟重试\n"
                "  2. 检查 Provider 状态页确认是否宕机\n"
                "  3. 临时切换到其他 Provider\n"
                "\n" + fold
            )

        err_lower = err_str.lower()
        is_conn = any(kw in err_lower for kw in (
            "connection refused", "connection reset", "connectionerror",
            "connecterror", "errno 10061", "errno 10054", "cannot connect",
            "name or service not known", "getaddrinfo", "timed out", "timeout", "timedout",
        ))
        if is_conn:
            return (
                "无法连接到 Provider 服务器。\n"
                "Base URL: " + base_url + "\n"
                "模型: " + model + "\n"
                "可能原因:\n"
                "  1. 网络不通 —— 检查是否需要代理/VPN\n"
                "  2. Base URL 地址拼写错误\n"
                "  3. 服务器防火墙阻止了连接\n"
                "  4. 本地防火墙/杀毒软件拦截\n"
                "\n" + fold
            )

        return (
            "请求失败。\n"
            "模型: " + model + "\n"
            "Base URL: " + base_url + "\n"
            "无法自动判断原因，以下是原始报错（可能需要搜索错误码定位）:\n"
            "\n" + fold
        )


    @staticmethod
    def _extract_usage(response) -> dict:
        usage: dict = {}
        if not hasattr(response, "usage") or response.usage is None:
            return usage
        u = response.usage
        usage["prompt_tokens"] = getattr(u, "prompt_tokens", 0) or 0
        usage["completion_tokens"] = getattr(u, "completion_tokens", 0) or 0
        usage["total_tokens"] = getattr(u, "total_tokens", 0) or 0
        details = getattr(u, "prompt_tokens_details", None)
        if details:
            usage["cached_tokens"] = getattr(details, "cached_tokens", 0) or 0
        return usage

    @staticmethod
    def _extract_content(content) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            chunks: list[str] = []
            for item in content:
                if isinstance(item, str):
                    chunks.append(item)
                    continue
                text = getattr(item, "text", None)
                if text:
                    chunks.append(text)
            return "".join(chunks)
        return str(content or "")

    def embed(self, texts: list[str], model: str = "text-embedding-v3") -> list[list[float]]:
        """Compute embedding vectors for a list of texts.

        Uses DashScope's text-embedding API (OpenAI-compatible).
        Returns a list of vectors (one per input text).
        """
        if not texts:
            return []
        log.info("[embed] Computing embeddings for %d texts, model=%s", len(texts), model)
        try:
            response = self.client.embeddings.create(
                model=model,
                input=texts,
            )
            vectors = [item.embedding for item in response.data]
            log.info("[embed] Got %d vectors, dim=%d", len(vectors), len(vectors[0]) if vectors else 0)
            return vectors
        except Exception as exc:
            log.error("[embed] Embedding failed: %s", exc)
            raise RuntimeError(f"Embedding API call failed: {exc}") from exc
