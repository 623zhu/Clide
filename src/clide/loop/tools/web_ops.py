from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from clide.loop.tools.base import BaseTool


class WebSearchTool(BaseTool):
    name = "web_search"
    description = (
        "通过 Tavily 搜索互联网获取最新文档、报错信息或技术资料，返回标题、URL 和摘要。"
        "仅在本地代码库信息不足或需要查外部资料时使用。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "搜索关键词，尽量简洁具体",
            },
            "max_results": {
                "type": "integer",
                "description": "最多返回多少条结果，默认 5，上限 10",
                "minimum": 1,
                "maximum": 10,
            },
            "topic": {
                "type": "string",
                "enum": ["general", "news"],
                "description": "搜索主题：general（默认，通用/技术文档）或 news（近期新闻动态）",
            },
            "include_domains": {
                "type": "array",
                "items": {"type": "string"},
                "description": "可选，只搜索指定域名（如 [\"docs.python.org\"]）",
            },
        },
        "required": ["query"],
    }

    def __init__(
        self,
        api_key: str,
        *,
        endpoint: str = "https://api.tavily.com/search",
        timeout: float = 15.0,
        max_snippet_chars: int = 500,
    ):
        self.api_key = api_key
        self.endpoint = endpoint
        self.timeout = timeout
        self.max_snippet_chars = max_snippet_chars

    def run(
        self,
        query: str,
        max_results: int = 5,
        topic: str = "general",
        include_domains: list[str] | None = None,
    ) -> str:
        query = query.strip()
        if not query:
            raise ValueError("query 不能为空")

        api_key = self.api_key.strip()
        if not api_key:
            raise ValueError(
                "未配置 tavily_api_key，请在 settings.json 或环境变量 TAVILY_API_KEY 中配置"
            )

        if topic not in ("general", "news"):
            raise ValueError("topic 只能是 'general' 或 'news'")

        max_results = min(max(1, max_results), 10)

        payload: dict[str, Any] = {
            "query": query,
            "max_results": max_results,
            "search_depth": "basic",
            "topic": topic,
        }
        if include_domains:
            cleaned = [d.strip() for d in include_domains if isinstance(d, str) and d.strip()]
            if cleaned:
                payload["include_domains"] = cleaned

        data = self._post_json(payload, api_key)
        results = data.get("results") or []
        if not results:
            return f"未找到与 {query!r} 相关的搜索结果"

        blocks: list[str] = []
        for idx, item in enumerate(results, start=1):
            title = (item.get("title") or "(无标题)").strip()
            url = (item.get("url") or "").strip()
            snippet = self._truncate((item.get("content") or "").strip())
            lines = [f"[{idx}] {title}"]
            if url:
                lines.append(f"URL: {url}")
            if snippet:
                lines.append(snippet)
            blocks.append("\n".join(lines))

        return f"共找到 {len(blocks)} 条搜索结果（query={query!r}）：\n\n" + "\n\n".join(blocks)

    # 发送 POST 请求并解析 JSON 响应
    def _post_json(self, payload: dict[str, Any], api_key: str) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", errors="replace").strip()[:300]
            except OSError:
                pass
            if e.code == 401:
                raise RuntimeError("Tavily API Key 无效或已过期") from e
            if e.code == 429:
                raise RuntimeError("Tavily API 超出限流或免费额度已用完") from e
            raise RuntimeError(f"Tavily 搜索请求失败 (HTTP {e.code}): {detail}") from e
        except TimeoutError as e:
            raise RuntimeError(f"搜索请求超时（>{self.timeout}s）") from e
        except urllib.error.URLError as e:
            if isinstance(e.reason, TimeoutError):
                raise RuntimeError(f"搜索请求超时（>{self.timeout}s）") from e
            raise RuntimeError(f"网络请求失败: {e.reason}") from e

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as e:
            raise RuntimeError("搜索接口返回了非法的 JSON 数据") from e

        if not isinstance(parsed, dict):
            raise RuntimeError("搜索接口返回格式异常")
        return parsed

    # 截断文本，避免过长
    def _truncate(self, text: str) -> str:
        if len(text) <= self.max_snippet_chars:
            return text
        return text[: self.max_snippet_chars].rstrip() + "..."
