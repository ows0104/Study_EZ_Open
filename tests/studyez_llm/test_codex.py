"""CLI 경계 회귀 검사: 가림, 완료 판정, 구조화 출력, 재개, 사용량 중복 계산."""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from quizbank import session as bank
from quizgen import session
from runner import agent
from studyez_llm import codex


@pytest.fixture(autouse=True)
def local_usage_log(monkeypatch, tmp_path):
    monkeypatch.setenv('STUDYEZ_CODEX_USAGE_DIR', str(tmp_path / 'usage'))


def test_default_model_is_gpt_6_2_sol_unless_overridden(monkeypatch):
    monkeypatch.delenv('STUDYEZ_MODEL', raising=False)
    assert codex.model_name() == codex.JUDGE_MODEL == 'gpt-6.2-sol'
    monkeypatch.setenv('STUDYEZ_MODEL', 'gpt-6.1-sol')
    assert codex.model_name() == 'gpt-6.1-sol'
    assert codex.model_name('gpt-6.2-astra') == 'gpt-6.2-astra'


def events(text='{"ok":true}', *, extra=()):
    return "\n".join(json.dumps(e) for e in [
        {"type": "thread.started", "thread_id": "test-session"},
        *extra,
        {"type": "item.completed", "item": {"type": "agent_message", "text": text}},
        {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 60,
                                              "output_tokens": 7}},
    ])


def test_usage_does_not_count_cached_tokens_twice():
    result = codex.parse_events(events(), model="gpt-6.1-sol", blind=True)
    assert result["usage"] == {"input_tokens": 40, "cache_read_input_tokens": 60,
                               "cache_creation_input_tokens": 0, "output_tokens": 7}
    assert result["models"] == {"gpt-6.1-sol": 7}
    assert result["session_id"] == "test-session"
    assert result["cost_usd"] is None


@pytest.mark.parametrize("extra", [
    {"type": "turn.failed", "error": {"message": "usage limit reached"}},
    {"type": "error", "message": "401 Unauthorized"},
    {"type": "item.started", "item": {"type": "command_execution"}},
    {"type": "item.completed", "item": {"type": "mcp_tool_call"}},
])
def test_failed_or_tool_using_blind_session_is_rejected(extra):
    with pytest.raises(codex.SessionError):
        codex.parse_events(events(extra=[extra]), model="gpt-6.1-sol", blind=True)


def test_startup_warning_is_preserved_without_hiding_completed_response():
    warning = {"type": "item.completed", "item": {"type": "error", "message": "tool disabled"}}
    result = codex.parse_events(events(extra=[warning]), model="gpt-6.1-sol", blind=True)
    assert result["warnings"] == ["tool disabled"]


def test_recovered_stream_retains_response_and_usage():
    warning = {"type": "error", "message": "Reconnecting... 2/5 (websocket closed)"}
    result = codex.parse_events(events(extra=[warning]), model="gpt-6.1-sol", blind=True)
    assert result["text"] == '{"ok":true}'
    assert result["usage"]["output_tokens"] == 7
    assert result["warnings"] == [warning["message"]]


@pytest.mark.parametrize("completed_before", [False, True])
def test_stream_reconnect_without_later_completion_fails(completed_before):
    warning = json.dumps({"type": "error", "message": "Reconnecting... 2/5 (websocket closed)"})
    stdout = (events() + "\n" if completed_before else "") + warning
    with pytest.raises(codex.SessionError, match="Reconnecting"):
        codex.parse_events(stdout, model="gpt-6.1-sol", blind=False)


@pytest.mark.parametrize("stdout", ["not json", "[]", '{"type":"turn.started"}', events("")])
def test_truncated_or_empty_output_fails(stdout):
    with pytest.raises(codex.SessionError):
        codex.parse_events(stdout, model="gpt-6.1-sol", blind=False)


def test_blind_cli_is_isolated(monkeypatch):
    monkeypatch.setenv("STUDYEZ_CODEX_BIN", "codex.exe")
    monkeypatch.delenv("STUDYEZ_MODEL", raising=False)
    def fake(argv, **kw):
        assert argv[:3] == ["codex.exe", "exec", "--json"]
        assert "--ephemeral" in argv
        assert "--ignore-user-config" in argv and "--ignore-rules" in argv
        assert "read-only" in argv and "features.shell_tool=false" in argv
        assert "features.unified_exec=false" in argv and "features.view_image=false" in argv
        assert 'web_search="disabled"' in argv and "project_doc_max_bytes=0" in argv
        assert kw["cwd"] != Path.cwd() and not list(kw["cwd"].iterdir())
        assert argv[-1] == "-" and kw["input"] == "question only"
        return SimpleNamespace(returncode=0, stdout=events(), stderr="")
    monkeypatch.setattr(codex, "run_process", fake)
    data, info = session.run_blind("question only")
    assert data == {"ok": True} and info["session_id"] == "test-session"

def test_blind_native_image_attachment_retains_tool_isolation(monkeypatch,tmp_path):
    monkeypatch.setenv('STUDYEZ_CODEX_BIN','codex.exe');image=tmp_path/'synthetic.png';image.write_bytes(b'synthetic attachment bytes')
    def fake(argv,**kw):
        assert argv[argv.index('--image')+1]==str(image.resolve())
        assert '--ephemeral'in argv and 'features.view_image=false'in argv and 'features.shell_tool=false'in argv
        assert 'mcp_servers={}'in argv and 'web_search="disabled"'in argv
        return SimpleNamespace(returncode=0,stdout=events(),stderr='')
    monkeypatch.setattr(codex,'run_process',fake)
    assert codex.run('Question image only',blind=True,images=[image])['text']=='{"ok":true}'


def test_author_resume_retains_workspace_and_pdf_adapter(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDYEZ_CODEX_BIN", "codex.exe")
    def fake(argv, **kw):
        assert argv[argv.index("resume") + 1] == "previous-session"
        assert "--ephemeral" not in argv and "workspace-write" in argv
        assert "features.shell_tool=true" in argv and "features.view_image=true" in argv
        if codex.os.name == "nt":
            assert 'windows.sandbox="elevated"' in argv
        assert kw["cwd"] == tmp_path.resolve()
        assert "view_image" in kw["input"] and "pdf.py" in kw["input"]
        return SimpleNamespace(returncode=0, stdout=events("written"), stderr="")
    monkeypatch.setattr(codex, "run_process", fake)
    assert session.run_agent("write", cwd=tmp_path, resume="previous-session",
                             previous_usage={})["text"] == "written"


SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}},
          "required": ["ok"], "additionalProperties": False}


def test_bank_passes_schema_file_and_verifies_output(monkeypatch):
    monkeypatch.setenv("STUDYEZ_CODEX_BIN", "codex.exe")
    def fake(argv, **kw):
        path = Path(argv[argv.index("--output-schema") + 1])
        assert json.loads(path.read_text()) == SCHEMA
        assert (path.parent / "instructions.md").read_text() == "system instruction"
        return SimpleNamespace(returncode=0, stdout=events(), stderr="")
    monkeypatch.setattr(codex, "run_process", fake)
    data, info = bank.run_structured("question", SCHEMA, system="system instruction", label="bank")
    assert data == {"ok": True} and info["input_tokens"] == 100


def test_bank_rejects_malformed_structured_output(monkeypatch):
    result = codex.parse_events(events('{"ok":"wrong type"}'), model="gpt-6.1-sol", blind=True)
    result["duration_ms"] = 100
    monkeypatch.setattr(codex, "run", lambda *a, **k: result)
    with pytest.raises(bank.SessionError, match="스키마"):
        bank.run_structured("q", SCHEMA, system="s", label="bank")


def test_model_override_and_old_claude_model_rejected(monkeypatch):
    monkeypatch.setenv("STUDYEZ_MODEL", "gpt-6-luna")
    assert codex.model_name() == "gpt-6-luna"
    assert codex.model_name("gpt-6-astra") == "gpt-6-astra"
    with pytest.raises(codex.SessionError, match="GPT"):
        codex.model_name("sonnet")


def test_process_failure_and_timeout_are_session_errors(monkeypatch):
    monkeypatch.setenv("STUDYEZ_CODEX_BIN", "codex.exe")
    monkeypatch.setattr(codex, "run_process", lambda *a, **k:
                        SimpleNamespace(returncode=1, stdout="", stderr="401 Unauthorized"))
    with pytest.raises(codex.SessionError, match="401"):
        session.run_blind("q")
    def timeout(*a, **k):
        raise subprocess.TimeoutExpired("codex", 1)
    monkeypatch.setattr(codex, "run_process", timeout)
    with pytest.raises(codex.SessionError, match="1초"):
        session.run_blind("q", timeout=1)


@pytest.mark.parametrize("message", ["You've hit your usage limit. Try again later.",
                                     "Rate limit reached for gpt-6.1-sol", "insufficient_quota"])
def test_codex_limits_enter_existing_runner_wait_path(message):
    assert agent.limit_reason(["멈췄다 — " + message]).startswith("세션 한도에 걸렸다")


@pytest.mark.parametrize("message", ["Not logged in", "401 Unauthorized", "refresh_token_reused"])
def test_codex_auth_failure_and_old_log_are_distinguished(message):
    assert "codex login" in agent.auth_reason(["멈췄다 — " + message])
    assert agent.auth_reason([message + "\n멈췄다 — JSON validation failed"]) == ""


def test_resumed_usage_counts_only_the_new_stage(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDYEZ_CODEX_BIN", "codex.exe")
    monkeypatch.setattr(codex, "run_process", lambda *a, **k:
                        SimpleNamespace(returncode=0, stdout=events(), stderr=""))
    old = {"input_tokens": 25, "output_tokens": 3, "cache_read_input_tokens": 50,
           "cache_creation_input_tokens": 0}
    result = session.run_agent("continue", cwd=tmp_path, resume="previous", previous_usage=old)
    assert result["usage"] == {"input_tokens": 15, "output_tokens": 4,
                               "cache_read_input_tokens": 10, "cache_creation_input_tokens": 0}
    assert result["session_usage"]["output_tokens"] == 7
    assert sum(result["models"].values()) == 4


@pytest.mark.parametrize('stdout,stderr', [(None, 'process terminated'), ('process terminated', None), (None, None)])
def test_process_failure_without_captured_streams(monkeypatch, tmp_path, stdout, stderr):
    monkeypatch.setenv('STUDYEZ_CODEX_BIN', 'codex.exe')
    monkeypatch.setattr(codex, 'run_process', lambda *a, **k:
                        SimpleNamespace(returncode=3221225773, stdout=stdout, stderr=stderr))
    with pytest.raises(codex.SessionError, match='3221225773'):
        codex.run('inspect', blind=False, cwd=tmp_path)


def test_resumed_usage_requires_a_baseline(tmp_path):
    with pytest.raises(codex.SessionError, match="session_usage"):
        session.run_agent("continue", cwd=tmp_path, resume="previous")


@pytest.mark.skipif(codex.os.name != "nt", reason="Windows desktop installation")
def test_scheduled_runner_finds_desktop_cli_without_path(monkeypatch, tmp_path):
    monkeypatch.delenv("STUDYEZ_CODEX_BIN", raising=False)
    monkeypatch.setattr(codex.shutil, "which", lambda name: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    installed = tmp_path / "OpenAI" / "Codex" / "bin" / "build" / "codex.exe"
    installed.parent.mkdir(parents=True)
    installed.touch()
    assert codex.executable() == str(installed)


def test_author_scratch_folder_is_opened_for_writing(monkeypatch, tmp_path):
    """쓰기 허용은 cwd 하위뿐이다. 쪽 이미지 폴더는 --add-dir로 따로 열어야 한다."""
    monkeypatch.setenv("STUDYEZ_CODEX_BIN", "codex.exe")
    scratch = tmp_path / "pages"
    scratch.mkdir()
    def fake(argv, **kw):
        assert argv[argv.index("--add-dir") + 1] == str(scratch.resolve())
        assert scratch.resolve().as_posix() in kw["input"]
        return SimpleNamespace(returncode=0, stdout=events("written"), stderr="")
    monkeypatch.setattr(codex, "run_process", fake)
    assert session.run_agent("write", cwd=tmp_path, scratch=scratch)["text"] == "written"


def test_blind_session_never_gets_extra_writable_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDYEZ_CODEX_BIN", "codex.exe")
    argv = codex.command(model="gpt-test", blind=True, writable=[tmp_path])
    assert "--add-dir" not in argv and "read-only" in argv


def test_every_session_uses_the_provider_with_the_longer_idle_limit(monkeypatch):
    """docs/changes/2026-11-24-main-quiz-speed-2: the built-in `openai` provider drops a response that is silent for
    300 seconds and starts it over; the CLI refuses to change a built-in provider, so the same login and transport
    are defined once more under another id with a 900-second limit."""
    monkeypatch.setenv("STUDYEZ_CODEX_BIN", "codex.exe")
    for blind in (True, False):
        argv = codex.command(model="gpt-test", blind=blind)
        config = dict(a.split("=", 1) for a in argv[argv.index("-c") + 1::2] if "=" in a and argv[argv.index(a) - 1] == "-c")
        assert config["model_provider"] == '"studyez"' and "model_providers.openai" not in " ".join(argv)
        assert config["model_providers.studyez.requires_openai_auth"] == "true"
        assert config["model_providers.studyez.wire_api"] == '"responses"'
        assert config["model_providers.studyez.supports_websockets"] == "true"
        assert config["model_providers.studyez.stream_idle_timeout_ms"] == "900000"


MISMATCH = ('Error: thread/resume: thread/resume failed: This chat uses openai, but your current provider is studyez. '
            'Switch to openai to continue. (code -32600), data: {"type":"modelProviderMismatch","modelProvider":"openai",'
            '"currentModelProvider":"studyez"}')


def test_a_session_made_before_the_provider_change_is_resumed_under_the_built_in_one(monkeypatch, tmp_path):
    """The CLI resumes a session only under the provider it was made with, and refuses before any model call."""
    monkeypatch.setenv("STUDYEZ_CODEX_BIN", "codex.exe")
    seen = []

    def fake(argv, **kw):
        seen.append(argv)
        return SimpleNamespace(returncode=1, stdout="", stderr=MISMATCH) if len(seen) == 1 else \
            SimpleNamespace(returncode=0, stdout=events(), stderr="")
    monkeypatch.setattr(codex, "run_process", fake)
    old = {"input_tokens": 25, "output_tokens": 3, "cache_read_input_tokens": 50, "cache_creation_input_tokens": 0}
    result = session.run_agent("continue", cwd=tmp_path, resume="previous", previous_usage=old)
    assert result["usage"]["output_tokens"] == 4 and len(seen) == 2
    assert 'model_provider="studyez"' in seen[0] and 'model_provider="openai"' in seen[1]
    assert not any(a.startswith("model_providers.") for a in seen[1])
    assert seen[0][seen[0].index("resume"):] == seen[1][seen[1].index("resume"):]   # the same session, schema and prompt


def test_a_new_session_or_another_failure_is_not_run_again_under_the_built_in_provider(monkeypatch, tmp_path):
    monkeypatch.setenv("STUDYEZ_CODEX_BIN", "codex.exe")
    seen = []

    def fake(argv, **kw):
        seen.append(argv)
        return SimpleNamespace(returncode=1, stdout="", stderr=MISMATCH if len(seen) == 1 else "usage limit")
    monkeypatch.setattr(codex, "run_process", fake)
    with pytest.raises(codex.SessionError):   # not a resume: the text alone changes nothing
        session.run_agent("write", cwd=tmp_path)
    old = {"input_tokens": 25, "output_tokens": 3, "cache_read_input_tokens": 50, "cache_creation_input_tokens": 0}
    with pytest.raises(codex.SessionError, match="usage limit"):   # a resume that fails for another reason
        session.run_agent("continue", cwd=tmp_path, resume="previous", previous_usage=old)
    assert len(seen) == 2


def _pwsh(monkeypatch, tmp_path, name='nt'):
    exe = tmp_path / 'pwsh7' / 'pwsh.exe'
    exe.parent.mkdir()
    exe.write_bytes(b'')
    monkeypatch.setattr(codex, '_windows', lambda: name == 'nt')
    monkeypatch.setattr(codex, '_pwsh_dir', codex._UNPROBED)
    monkeypatch.setattr(codex, 'sandbox_command', lambda args: ['codex', 'sandbox', *args])
    monkeypatch.setenv('STUDYEZ_PWSH', str(exe.parent))
    monkeypatch.delenv('PROGRAMFILES', raising=False)
    monkeypatch.setenv('PATH', 'C:/old')
    return exe


def test_workers_get_a_sandbox_runnable_powershell_7_first_on_path(monkeypatch, tmp_path):
    """Windows PowerShell 5.1 turns piped Hangul into `?` (261202_06); the CLI takes the first `pwsh` on PATH."""
    exe = _pwsh(monkeypatch, tmp_path)
    calls = []

    def run(argv, **kw):
        calls.append((argv, kw['env']['PATH']))
        assert Path(kw['cwd']).is_dir() and not list(Path(kw['cwd']).iterdir())  # never the repository root
        return subprocess.CompletedProcess(argv, 0, '7.7.0\n', '')
    assert codex.pwsh_dir(run=run) == str(exe.parent)
    assert calls == [(['codex', 'sandbox', str(exe), '-NoProfile', '-Command', '$PSVersionTable.PSVersion.ToString()'], 'C:/old')]
    assert codex.child_env()['PATH'] == str(exe.parent) + codex.os.pathsep + 'C:/old'
    assert len(calls) == 1  # once per process
    monkeypatch.setattr(codex, '_pwsh_dir', codex._UNPROBED)
    monkeypatch.setenv('STUDYEZ_PWSH', str(exe))  # the exe itself is accepted too
    assert codex.pwsh_dir(run=run) == str(exe.parent)


@pytest.mark.parametrize('result', [
    subprocess.CompletedProcess([], 0, '7.6.10\n', ''),   # needs root-drive read access in the sandbox
    subprocess.CompletedProcess([], 0, '5.1.26100.9818\n', ''),
    subprocess.CompletedProcess([], 1, '', 'CreateProcessAsUserW failed: 5'),
    OSError('codex missing'),
    subprocess.TimeoutExpired('codex', 120),
])
def test_a_powershell_the_sandbox_cannot_run_is_never_put_on_path(monkeypatch, tmp_path, capsys, result):
    """One the sandbox user cannot start does not fall back to 5.1: every worker command dies with access denied."""
    _pwsh(monkeypatch, tmp_path)

    def run(argv, **kw):
        if isinstance(result, Exception):
            raise result
        return result
    assert codex.pwsh_dir(run=run) is None
    assert codex.child_env()['PATH'] == 'C:/old'
    out = capsys.readouterr().out
    assert out.count('PowerShell 5.1') == 1 and 'pwsh.exe' in out


def test_no_powershell_7_warns_once_and_other_systems_do_not_look(monkeypatch, tmp_path, capsys):
    _pwsh(monkeypatch, tmp_path)
    monkeypatch.setenv('STUDYEZ_PWSH', str(tmp_path / 'missing'))
    never = lambda *a, **kw: pytest.fail('nothing to probe')
    assert codex.pwsh_dir(run=never) is None and codex.pwsh_dir(run=never) is None
    assert capsys.readouterr().out.count('STUDYEZ_PWSH') == 1
    _pwsh(monkeypatch, tmp_path / 'posix' if (tmp_path / 'posix').mkdir() is None else tmp_path, name='posix')
    assert codex.pwsh_dir(run=never) is None and capsys.readouterr().out == ''
