import io
import json
import urllib.error
import urllib.request
import pytest
from clide.loop.tools.web_ops import WebFetchTool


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


def test_fetch_success_and_request_shape(monkeypatch: pytest.MonkeyPatch):
    captured: dict = {}
    target_url = "https://docs.python.org/3/library/pathlib.html"
    _mock_urlopen(
        monkeypatch,
        {
            "results": [
                {
                    "url": target_url,
                    "raw_content": "# pathlib\n\nObject-oriented filesystem paths.",
                }
            ],
            "failed_results": [],
        },
        capture=captured,
    )

    tool = WebFetchTool(api_key="tvly-test-key", timeout=25.0)
    out = tool.run(url=target_url, extract_depth="advanced")

    assert captured["url"] == "https://api.tavily.com/extract"
    assert captured["method"] == "POST"
    assert captured["headers"]["Authorization"] == "Bearer tvly-test-key"
    assert captured["timeout"] == 25.0
    assert captured["body"] == {
        "urls": [target_url],
        "extract_depth": "advanced",
        "format": "markdown",
    }

    assert f"URL: {target_url}" in out
    assert "已截断" not in out
    assert "# pathlib" in out
    assert "Object-oriented filesystem paths." in out


def test_fetch_pagination_and_clamping(monkeypatch: pytest.MonkeyPatch):
    target_url = "https://example.com/long-doc"
    full_text = "A" * 500 + "B" * 300
    _mock_urlopen(
        monkeypatch,
        {"results": [{"url": target_url, "raw_content": full_text}]},
    )

    tool = WebFetchTool(api_key="tvly-test-key")
    # max_chars < 500 会被夹紧到 500，offset < 0 会被夹紧到 0
    first = tool.run(url=target_url, offset=-10, max_chars=100)
    assert "第 0-500 字符 / 共 800 字符，已截断" in first
    assert "offset=500" in first
    assert ("A" * 500) in first
    assert "B" not in first.split("\n\n", 1)[1]

    second = tool.run(url=target_url, offset=500, max_chars=500)
    assert "第 500-800 字符 / 共 800 字符" in second
    assert "已截断" not in second
    assert second.endswith("B" * 300)

    with pytest.raises(ValueError, match="超出页面正文总字符数"):
        tool.run(url=target_url, offset=800)


def test_fetch_empty_content(monkeypatch: pytest.MonkeyPatch):
    target_url = "https://example.com/empty"
    _mock_urlopen(
        monkeypatch,
        {"results": [{"url": target_url, "raw_content": "   "}]},
    )
    tool = WebFetchTool(api_key="tvly-test-key")
    out = tool.run(url=target_url)
    assert "页面正文为空" in out


def test_fetch_failed_results(monkeypatch: pytest.MonkeyPatch):
    target_url = "https://example.com/404"
    _mock_urlopen(
        monkeypatch,
        {
            "results": [],
            "failed_results": [{"url": target_url, "error": "404 Not Found"}],
        },
    )
    tool = WebFetchTool(api_key="tvly-test-key")
    with pytest.raises(RuntimeError, match="404 Not Found"):
        tool.run(url=target_url)

    _mock_urlopen(monkeypatch, {"results": [], "failed_results": []})
    with pytest.raises(RuntimeError, match="未能从"):
        tool.run(url=target_url)


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "example.com/no-scheme",
        "file:///etc/passwd",
        "ftp://example.com/a",
        "https://",
    ],
)
def test_invalid_urls_rejected(bad_url: str):
    tool = WebFetchTool(api_key="tvly-test-key")
    with pytest.raises(ValueError, match="无效的 URL"):
        tool.run(url=bad_url)


def test_validation_errors():
    tool = WebFetchTool(api_key="tvly-test-key")
    with pytest.raises(ValueError, match="extract_depth"):
        tool.run(url="https://example.com", extract_depth="deep")

    empty_key_tool = WebFetchTool(api_key="")
    with pytest.raises(ValueError, match="tavily_api_key"):
        empty_key_tool.run(url="https://example.com")


def test_http_error_propagates(monkeypatch: pytest.MonkeyPatch):
    def fake_urlopen(req, timeout):
        raise urllib.error.HTTPError(
            req.full_url,
            401,
            "Unauthorized",
            hdrs={},
            fp=io.BytesIO(b"{}"),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    tool = WebFetchTool(api_key="tvly-bad-key")
    with pytest.raises(RuntimeError, match="无效或已过期"):
        tool.run(url="https://example.com")
