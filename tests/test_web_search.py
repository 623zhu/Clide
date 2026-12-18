import io
import json
import urllib.error
import urllib.request
import pytest
from clide.loop.tools.web_ops import WebSearchTool


class _FakeResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _mock_urlopen(monkeypatch: pytest.MonkeyPatch, payload: dict, capture: dict | None = None):
    def fake_urlopen(req: urllib.request.Request, timeout: float):
        if capture is not None:
            capture["url"] = req.full_url
            capture["method"] = req.get_method()
            capture["headers"] = dict(req.header_items())
            capture["body"] = json.loads(req.data.decode("utf-8"))
            capture["timeout"] = timeout
        return _FakeResponse(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)


def test_search_success_and_request_shape(monkeypatch: pytest.MonkeyPatch):
    captured: dict = {}
    _mock_urlopen(
        monkeypatch,
        {
            "results": [
                {
                    "title": "Python pathlib docs",
                    "url": "https://docs.python.org/3/library/pathlib.html",
                    "content": "Object-oriented filesystem paths.",
                },
                {
                    "title": "Real Python pathlib",
                    "url": "https://realpython.com/python-pathlib/",
                    "content": "Guide to pathlib in Python.",
                },
            ]
        },
        capture=captured,
    )

    tool = WebSearchTool(api_key="tvly-test-key", timeout=12.0)
    out = tool.run(
        query="python pathlib",
        max_results=3,
        topic="general",
        include_domains=["docs.python.org", "  "],
    )

    assert captured["url"] == "https://api.tavily.com/search"
    assert captured["method"] == "POST"
    assert captured["headers"]["Authorization"] == "Bearer tvly-test-key"
    assert captured["timeout"] == 12.0
    assert captured["body"] == {
        "query": "python pathlib",
        "max_results": 3,
        "search_depth": "basic",
        "topic": "general",
        "include_domains": ["docs.python.org"],
    }

    assert "共找到 2 条搜索结果" in out
    assert "[1] Python pathlib docs" in out
    assert "URL: https://docs.python.org/3/library/pathlib.html" in out
    assert "Object-oriented filesystem paths." in out
    assert "[2] Real Python pathlib" in out


def test_max_results_clamped(monkeypatch: pytest.MonkeyPatch):
    captured: dict = {}
    _mock_urlopen(monkeypatch, {"results": []}, capture=captured)
    tool = WebSearchTool(api_key="tvly-test-key")

    tool.run(query="abc", max_results=99)
    assert captured["body"]["max_results"] == 10

    tool.run(query="abc", max_results=0)
    assert captured["body"]["max_results"] == 1


def test_snippet_truncation(monkeypatch: pytest.MonkeyPatch):
    _mock_urlopen(
        monkeypatch,
        {
            "results": [
                {
                    "title": "Long page",
                    "url": "https://example.com",
                    "content": "a" * 100,
                }
            ]
        },
    )
    tool = WebSearchTool(api_key="tvly-test-key", max_snippet_chars=20)
    out = tool.run(query="long")
    assert ("a" * 20 + "...") in out
    assert ("a" * 21) not in out


def test_empty_results(monkeypatch: pytest.MonkeyPatch):
    _mock_urlopen(monkeypatch, {"results": []})
    tool = WebSearchTool(api_key="tvly-test-key")
    out = tool.run(query="nothing-here")
    assert "未找到" in out


def test_validation_errors():
    tool = WebSearchTool(api_key="tvly-test-key")
    with pytest.raises(ValueError, match="query 不能为空"):
        tool.run(query="   ")
    with pytest.raises(ValueError, match="topic"):
        tool.run(query="hello", topic="invalid")

    empty_key_tool = WebSearchTool(api_key="")
    with pytest.raises(ValueError, match="tavily_api_key"):
        empty_key_tool.run(query="hello")


@pytest.mark.parametrize(
    ("code", "expected_msg"),
    [
        (401, "无效或已过期"),
        (429, "限流或免费额度"),
        (500, "HTTP 500"),
    ],
)
def test_http_errors(monkeypatch: pytest.MonkeyPatch, code: int, expected_msg: str):
    def fake_urlopen(req, timeout):
        raise urllib.error.HTTPError(
            req.full_url,
            code,
            "err",
            hdrs={},
            fp=io.BytesIO(b'{"error": "boom"}'),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    tool = WebSearchTool(api_key="tvly-test-key")
    with pytest.raises(RuntimeError, match=expected_msg):
        tool.run(query="test")


def test_network_and_timeout_errors(monkeypatch: pytest.MonkeyPatch):
    tool = WebSearchTool(api_key="tvly-test-key", timeout=5.0)

    def raise_timeout(req, timeout):
        raise urllib.error.URLError(TimeoutError("timed out"))

    monkeypatch.setattr(urllib.request, "urlopen", raise_timeout)
    with pytest.raises(RuntimeError, match="超时"):
        tool.run(query="test")

    def raise_url_error(req, timeout):
        raise urllib.error.URLError("DNS lookup failed")

    monkeypatch.setattr(urllib.request, "urlopen", raise_url_error)
    with pytest.raises(RuntimeError, match="网络请求失败"):
        tool.run(query="test")


def test_invalid_json_response(monkeypatch: pytest.MonkeyPatch):
    def fake_urlopen(req, timeout):
        return _FakeResponse(b"not-json")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    tool = WebSearchTool(api_key="tvly-test-key")
    with pytest.raises(RuntimeError, match="非法"):
        tool.run(query="test")
