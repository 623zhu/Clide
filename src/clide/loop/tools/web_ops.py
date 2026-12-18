from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from clide.loop.tools.base import BaseTool


def _tavily_post_json(
    endpoint: str,
    payload: dict[str, Any],
    api_key: str,
    timeout: float,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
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
        raise RuntimeError(f"Tavily 请求失败 (HTTP {e.code}): {detail}") from e
    except TimeoutError as e:
        raise RuntimeError(f"请求超时（>{timeout}s）") from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, TimeoutError):
            raise RuntimeError(f"请求超时（>{timeout}s）") from e
        raise RuntimeError(f"网络请求失败: {e.reason}") from e

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError("接口返回了非法的 JSON 数据") from e

    if not isinstance(parsed, dict):
        raise RuntimeError("接口返回格式异常")
    return parsed


def _validate_http_url(raw_url: str) -> str:
    url = raw_url.strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"无效的 URL: {raw_url!r}（仅支持 http:// 或 https://）")
    return url


class WebSearchTool(BaseTool):
    name = "web_search"
    description = (
        "通过 Tavily 搜索互联网获取最新文档、报错信息或技术资料，返回标题、URL 和摘要。"
        "仅在本地代码库信息不足或需要查外部资料时使用；如需查看具体网页正文请调用 web_fetch。"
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

        data = _tavily_post_json(self.endpoint, payload, api_key, self.timeout)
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

    def _truncate(self, text: str) -> str:
        if len(text) <= self.max_snippet_chars:
            return text
        return text[: self.max_snippet_chars].rstrip() + "..."


class WebFetchTool(BaseTool):
    name = "web_fetch"
    description = (
        "通过 Tavily Extract 提取指定网页的 Markdown 正文内容。"
        "适合在 web_search 找到链接后深入阅读完整文档或报错详情；"
        "超长页面可通过 offset 和 max_chars 分段读取。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "要抓取的网页完整 URL（必须以 http:// 或 https:// 开头）",
            },
            "extract_depth": {
                "type": "string",
                "enum": ["basic", "advanced"],
                "description": "提取深度：basic（默认，更快）或 advanced（更适合复杂表格/动态页面）",
            },
            "offset": {
                "type": "integer",
                "description": "起始字符偏移量（从 0 开始），用于分段读取超长网页，默认 0",
                "minimum": 0,
            },
            "max_chars": {
                "type": "integer",
                "description": "单次最多返回的字符数，默认 8000，范围 500-20000",
                "minimum": 500,
                "maximum": 20000,
            },
        },
        "required": ["url"],
    }

    def __init__(
        self,
        api_key: str,
        *,
        endpoint: str = "https://api.tavily.com/extract",
        timeout: float = 20.0,
    ):
        self.api_key = api_key
        self.endpoint = endpoint
        self.timeout = timeout

    def run(
        self,
        url: str,
        extract_depth: str = "basic",
        offset: int = 0,
        max_chars: int = 8000,
    ) -> str:
        clean_url = _validate_http_url(url)

        api_key = self.api_key.strip()
        if not api_key:
            raise ValueError(
                "未配置 tavily_api_key，请在 settings.json 或环境变量 TAVILY_API_KEY 中配置"
            )

        if extract_depth not in ("basic", "advanced"):
            raise ValueError("extract_depth 只能是 'basic' 或 'advanced'")

        offset = max(0, offset)
        max_chars = min(max(500, max_chars), 20000)

        payload = {
            "urls": [clean_url],
            "extract_depth": extract_depth,
            "format": "markdown",
        }
        data = _tavily_post_json(self.endpoint, payload, api_key, self.timeout)

        results = data.get("results") or []
        if not results:
            failed = data.get("failed_results") or []
            if failed:
                reason = failed[0].get("error") or "未知原因"
                raise RuntimeError(f"网页抓取失败 ({clean_url}): {reason}")
            raise RuntimeError(f"未能从 {clean_url} 提取到内容")

        content = (results[0].get("raw_content") or "").strip()
        if not content:
            return f"URL: {clean_url}\n（页面正文为空）"

        total = len(content)
        if offset >= total:
            raise ValueError(f"offset={offset} 超出页面正文总字符数 {total}")

        end = min(offset + max_chars, total)
        chunk = content[offset:end]
        if end < total:
            header = (
                f"URL: {clean_url}（第 {offset}-{end} 字符 / 共 {total} 字符，已截断；"
                f"如需继续阅读请传 offset={end}）"
            )
        else:
            header = f"URL: {clean_url}（第 {offset}-{end} 字符 / 共 {total} 字符）"

        return header + "\n\n" + chunk
