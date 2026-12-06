"""2026-12-06 ChatGPT 공유 페이지 새 형식(octane) 읽기."""
import json

import pytest

from runner import preview

USER_TEXT = "[261207_02] 연구설계1.pdf\n강의의 큰 흐름과 낯선 용어를 간략히 설명해줘."
ANSWER = ("# 연구설계 1\n\n이번 강의는 **역학연구의 첫 단계**를 다룬다. "
          "fileciteturn0file0" + "단면연구는 유병률을 본다. " * 40)


def _page(rows):
    transcript = {"label": "대화", "rows": rows, "templates": {
        "user": {"role": "user", "text": ""}, "assistant": {"role": "assistant"}}}
    return ('<!doctype html><html><head><title>이 채팅을 확인해 보세요</title></head><body>'
            '<script type="application/json" data-octane-native-signals>{"a": 1}</script>'
            '<script id="octane-conversation-transcript" type="application/json">'
            + json.dumps(transcript, ensure_ascii=False) + '</script></body></html>')


def _user():
    return {"key": "u1", "origin": "server", "frame": {
        "id": "u1", "role": "user", "text": USER_TEXT, "attachments": [],
        "fileAttachments": [{"kind": "file", "name": "파일을 업로드했습니다", "key": "masked-0"}]}}


def _assistant(markdown="", fallback=ANSWER):
    return {"key": "a1", "origin": "server",
            "frame": {"id": "a1", "role": "assistant", "isStreaming": False},
            "source": {"messageId": "a1", "markdown": markdown, "status": "complete",
                       "dil": {"kind": "dil", "status": "pending", "code": "DIL.render(...)",
                               "constants": {"0": "연구설계 1"}, "fallbackMarkdown": fallback}}}


def test_generative_ui_answer_is_read_from_fallback_markdown():
    turns, strategy = preview._extract(_page([_user(), _assistant()]))
    assert strategy == "octane transcript"
    assert [t.role for t in turns] == ["user", "assistant"]
    assert turns[0].text == USER_TEXT
    assert turns[1].text.startswith("# 연구설계 1")
    assert "filecite" not in turns[1].text and "" not in turns[1].text


def test_plain_markdown_answer_wins_over_fallback():
    turns, _ = preview._extract(_page([_user(), _assistant(markdown="평문 답 " * 100, fallback="다른 것")]))
    assert turns[1].text.startswith("평문 답")


def test_preview_shell_without_transcript_finds_nothing():
    shell = ('<!doctype html><html><head><title>이 채팅을 확인해 보세요</title></head>'
             '<body><a href="https://chatgpt.com/share/x">이 채팅을 확인해 보세요</a></body></html>')
    assert preview._extract(shell) == ([], "실패")


def test_fetch_asks_for_html_and_reads_new_page(monkeypatch):
    seen = {}
    page = _page([_user(), _assistant()]).encode("utf-8")

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return page

    def fake_urlopen(request, timeout):
        seen.update({k.lower(): v for k, v in request.header_items()})
        return Response()

    monkeypatch.setattr(preview.urllib.request, "urlopen", fake_urlopen)
    result = preview.fetch("https://chatgpt.com/share/6b15446d-46b0-83e8-8a29-233392c08c06")
    assert "text/html" in seen["accept"]
    assert result.strategy == "octane transcript"
    assert result.has_both_sides and result.chars >= preview.MIN_CHARS


@pytest.mark.parametrize("rows", [[_user()], [_assistant()]])
def test_one_sided_transcript_is_not_accepted(rows):
    turns, _ = preview._extract(_page(rows))
    assert len(turns) < 2
