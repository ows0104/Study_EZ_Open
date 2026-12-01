"""ChatGPT 로그인으로 Codex CLI를 실행하고 JSONL을 기존 사용량 계약으로 옮긴다."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from .execution import AlreadyRunning, claude_slot_limit, exclusive, run_process, slot, slot_limit
from . import telemetry

DEFAULT_MODEL = "gpt-6.2-sol"
JUDGE_MODEL = DEFAULT_MODEL

# 독립 평가에 사용자 커넥터·기억·브라우저·다른 에이전트를 싣지 않는다.
DISABLED_FEATURES = (
    "apps", "plugins", "remote_plugin", "memories", "multi_agent", "multi_agent_v2",
    "hooks", "browser_use", "browser_use_external", "computer_use", "in_app_browser",
    "code_mode", "artifact", "image_generation", "workspace_dependencies",
    "skill_search", "shell_snapshot", "goals",
)


# 내장 `openai` 공급자는 응답이 300초 동안 조용하면 끊고 처음부터 다시 받는다(`idle timeout waiting for websocket`).
# 구조화 출력·파일 쓰기 응답은 다 쓸 때까지 조용하고 출력은 초당 45~48토큰이라, 1.3만 토큰쯤부터 그 선에 걸려
# 같은 호출이 5분에도 40분에도 끝났다(docs/changes/2026-11-24-main-quiz-speed-2). 내장 공급자의 값은 CLI가 못 바꾸게
# 막으므로 같은 로그인·같은 전송을 쓰는 공급자를 하나 더 정의해 그 선만 늘린다. 단계 시한은 그대로 남는다.
PROVIDER = "studyez"
STREAM_IDLE_TIMEOUT_MS = 900_000
# A session can only be resumed under the provider it was made with (`modelProviderMismatch`): one made before
# this change, under the built-in provider, is resumed there, with the old 300-second limit.
BUILT_IN_PROVIDER = "openai"
PROVIDER_MISMATCH = "modelProviderMismatch"


class SessionError(RuntimeError):
    pass


# A call that ended because the network dropped: the CLI could not reach the model, so no answer came back.
# The runner laptop loses DNS several times a day (runs/agent.log 2026-11-10/11: "getaddrinfo failed",
# "No such host is known. (os error 11001)"); the CLI reconnects five times and then gives the turn up.
NETWORK_MARKERS = (
    "stream disconnected", "no such host", "getaddrinfo", "error sending request", "dns error",
    "failed to lookup address", "name resolution", "network is unreachable", "unreachable network",
    "unreachable host", "connection reset", "connection refused", "connection closed before",
    "forcibly closed", "os error 11001", "os error 10051", "os error 10054", "os error 10060", "os error 10065",
)
# Never a network drop, whatever else the text says: the provider refused the content or the account's limit.
NOT_NETWORK = ("limited access to this content for safety reasons", "[claude_content_restricted]", "usage limit",
               "rate limit", "quota")
NETWORK_HOSTS = ("chatgpt.com", "api.openai.com")


def network_failure(error: BaseException) -> bool:
    """True when a CLI session (SessionError, anywhere in the cause chain) ended on a network error.

    A time limit is not one: `초 안에 끝나지 않았다` stays a failure the administrator looks at."""
    parts, seen, cause, session = [], set(), error, False
    while cause is not None and id(cause) not in seen:
        seen.add(id(cause))
        parts.append(str(cause))
        session = session or isinstance(cause, SessionError)
        if isinstance(cause, subprocess.TimeoutExpired):
            return False
        cause = cause.__cause__ or cause.__context__
    text = " | ".join(parts).lower()
    if not session or "초 안에 끝나지 않았다" in text or any(m in text for m in NOT_NETWORK):
        return False
    return any(m in text for m in NETWORK_MARKERS)


def wait_for_network(*, limit: float = 900, step: float = 15, hosts=NETWORK_HOSTS,
                     resolve=socket.getaddrinfo, sleep=time.sleep, clock=time.monotonic) -> bool:
    """Wait until one model host resolves again; False when none did within `limit` seconds."""
    started = clock()
    while True:
        for host in hosts:
            try:
                resolve(host, 443)
                return True
            except OSError:
                continue
        if clock() - started >= limit:
            return False
        sleep(step)


def model_name(model: str | None = None) -> str:
    """실행할 모델 이름. `gpt-…`는 Codex, `claude-…`는 Claude Code CLI(provider)다. 다른 이름은 거절한다."""
    name = model or os.environ.get("STUDYEZ_MODEL") or DEFAULT_MODEL
    if not name.startswith(("gpt-", "claude-")):
        raise SessionError(f"GPT 또는 Claude 모델 이름이 필요하다: {name!r}. --model 또는 STUDYEZ_MODEL을 확인해라.")
    return name


def provider(model: str | None = None) -> str:
    """'codex' 또는 'claude' (docs/changes/2026-11-14-root-claude-provider)."""
    return "claude" if model_name(model).startswith("claude-") else "codex"


def executable() -> str:
    """예약 러너의 PATH에 없는 Windows 데스크톱 번들 CLI도 찾는다."""
    exe = os.environ.get("STUDYEZ_CODEX_BIN") or shutil.which("codex")
    if not exe and os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        root = Path(os.environ["LOCALAPPDATA"]) / "OpenAI" / "Codex" / "bin"
        candidates = list(root.glob("*/codex.exe"))
        if candidates:
            exe = str(max(candidates, key=lambda path: path.stat().st_mtime))
    if not exe:
        raise SessionError("codex CLI를 찾지 못했다. PATH 또는 STUDYEZ_CODEX_BIN을 확인해라.")
    return exe


def child_env() -> dict[str, str]:
    """This process's environment without the uv launcher's own PYTHONHOME.

    A uv venv launcher sets PYTHONHOME (and UV_INTERNAL__PYTHONHOME) to its base Python under
    AppData/Roaming/uv. Inherited by Codex, it makes every Python the model starts in the sandbox
    look there; the sandbox user cannot read it, so even a runnable Python dies with "No module named
    'encodings'" (26110901). It only describes the launcher itself, so children do not need it."""
    env = _base_env()
    folder = pwsh_dir()
    if folder:
        env["PATH"] = folder + os.pathsep + env.get("PATH", "")
    return env


def _base_env() -> dict[str, str]:
    env = dict(os.environ)
    home = env.pop("UV_INTERNAL__PYTHONHOME", None)
    if home is not None and env.get("PYTHONHOME") == home:
        env.pop("PYTHONHOME")
    return env


# Windows PowerShell 5.1은 파이프로 넘기는 글을 ASCII로 바꾼다(`$OutputEncoding`, 설정·환경 변수로 못 바꾸고
# CLI가 `-NoProfile`로 띄워 프로필도 안 읽는다). 일꾼이 `@'…'@ | python -`로 고친 한글이 `?`가 된다
# (docs/changes/2026-12-01-codex-pwsh7). CLI는 PATH에서 `pwsh`를 먼저 찾고, 7은 파이프가 UTF-8이다.
# 7.7 미만은 샌드박스에서 루트 드라이브 읽기 권한을 요구한다(CLI 안내문).
PWSH_MIN = (7, 7)
_UNPROBED = object()
_pwsh_dir: object = _UNPROBED


def _windows() -> bool:
    return os.name == "nt"


def pwsh_candidates() -> list[Path]:
    """`STUDYEZ_PWSH`(pwsh.exe 또는 그 폴더)가 먼저다. winget이 까는 MSIX 별칭(WindowsApps)은 샌드박스
    사용자가 실행하지 못해 CLI가 5.1로 돌아가므로 PATH는 믿지 않는다."""
    found = []
    chosen = os.environ.get("STUDYEZ_PWSH")
    if chosen:
        path = Path(chosen)
        found.append(path / "pwsh.exe" if path.is_dir() else path)
    if os.environ.get("PROGRAMFILES"):
        found.append(Path(os.environ["PROGRAMFILES"]) / "PowerShell" / "7" / "pwsh.exe")
    return [path for path in found if path.is_file()]


def pwsh_dir(run=subprocess.run) -> str | None:
    """샌드박스 사용자가 실제로 실행할 수 있는 PowerShell 7.7+의 폴더. 프로세스마다 한 번 확인한다.

    **샌드박스 안에서 띄워 본다.** 일꾼이 못 여는 pwsh를 PATH 앞에 두면 CLI가 5.1로 돌아가지 않고
    모든 명령이 「액세스가 거부되었습니다」로 죽는다(사용자 폴더 아래에 푼 것이 그랬다)."""
    global _pwsh_dir
    if _pwsh_dir is not _UNPROBED:
        return _pwsh_dir  # type: ignore[return-value]
    _pwsh_dir = None
    if not _windows():
        return None
    reason = "STUDYEZ_PWSH나 Program Files에 pwsh.exe가 없다"
    for exe in pwsh_candidates():
        try:
            # 빈 임시 폴더에서 띄운다. `codex sandbox`는 cwd를 쓰기 허용 폴더로 준비하느라 그 아래 전체에
            # 권한을 입힌다 — 저장소 루트에서는 2분 시한을 넘겼다(2026-12-01).
            with tempfile.TemporaryDirectory(prefix="studyez-pwsh-", ignore_cleanup_errors=True) as tmp:
                proc = run(sandbox_command([str(exe), "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"]),
                           cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=_base_env())
            version = tuple(int(part) for part in proc.stdout.strip().split(".")[:2])
        except (OSError, ValueError, subprocess.TimeoutExpired, SessionError) as cause:
            reason = f"{exe}: 샌드박스에서 실행하지 못했다 ({cause})"
            continue
        if proc.returncode == 0 and version >= PWSH_MIN:
            _pwsh_dir = str(exe.parent)
            return _pwsh_dir
        reason = f"{exe}: 샌드박스 실행 결과 {proc.returncode}, 버전 {proc.stdout.strip() or '?'} (7.7 이상이어야 한다)"
    print(f"⚠ Codex 일꾼이 Windows PowerShell 5.1을 쓴다 — 파이프(`… | python -`)가 한글을 ?로 바꾼다. {reason}. "
          "docs/commands.md 「러너 기계 준비물」", flush=True)
    return None


def sandbox_command(args: list[str]) -> list[str]:
    """Run `args` under the same writable sandbox a non-blind `exec` session gets (no model call)."""
    argv = [executable(), "sandbox", "-c", 'sandbox_mode="workspace-write"']
    if os.name == "nt":
        argv += ["-c", 'windows.sandbox="elevated"']
    return argv + list(args)


def command(*, model: str, blind: bool, resume: str | None = None,
            writable: list[Path] | None = None, provider: str = PROVIDER) -> list[str]:
    argv = [executable(), "exec", "--json", "--ignore-user-config", "--ignore-rules",
            "--skip-git-repo-check", "--model", model,
            "--sandbox", "read-only" if blind else "workspace-write"]
    config = {
        "model_provider": provider,
        **({f"model_providers.{PROVIDER}.name": "OpenAI",
            f"model_providers.{PROVIDER}.requires_openai_auth": True,
            f"model_providers.{PROVIDER}.wire_api": "responses",
            f"model_providers.{PROVIDER}.supports_websockets": True,
            f"model_providers.{PROVIDER}.stream_idle_timeout_ms": STREAM_IDLE_TIMEOUT_MS} if provider == PROVIDER else {}),
        "approval_policy": "never", "web_search": "disabled",
        "project_doc_max_bytes": 0, "mcp_servers": {},
        "sandbox_workspace_write.network_access": False,
        "features.shell_tool": not blind, "features.unified_exec": not blind,
        "features.view_image": not blind,
        "features.code_mode_host": not blind,
    }
    if os.name == "nt":
        # --ignore-user-config는 Windows sandbox 구현 선택도 지운다.
        # 구현을 지정하지 않으면 CLI가 workspace-write 요청을 read-only로 내린다.
        config["windows.sandbox"] = "elevated"
    for key, value in config.items():
        argv += ["-c", f"{key}={json.dumps(value)}"]
    for feature in DISABLED_FEATURES:
        argv += ["--disable", feature]
    if blind:
        argv += ["--ephemeral"]
    else:
        # 쓰기 허용은 cwd 하위뿐이다. 쪽 이미지처럼 cwd 밖에 쓸 폴더는 따로 연다.
        for folder in writable or []:
            argv += ["--add-dir", str(Path(folder).resolve())]
    if resume:
        argv += ["resume", resume]
    return argv


def parse_events(stdout: str, *, model: str, blind: bool) -> dict:
    text, sid, usage, turns, warnings = "", None, {}, 0, []
    reconnecting = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError as cause:
            raise SessionError("codex 출력이 JSONL이 아니다") from cause
        if not isinstance(event, dict):
            raise SessionError("codex 이벤트가 객체가 아니다")
        kind = event.get("type")
        if kind == "error" and str(event.get("message", "")).startswith("Reconnecting..."):
            # CLI can recover the stream and complete the same turn. Only a
            # later turn.completed proves recovery; truncated output still fails.
            reconnecting.append(str(event["message"]))
            continue
        if kind in ("error", "turn.failed"):
            raise SessionError(json.dumps(event.get("error") or event, ensure_ascii=False)[-1500:])
        if kind == "thread.started":
            sid = event.get("thread_id")
        if kind and kind.startswith("item."):
            item = event.get("item") or {}
            if item.get("type") == "error":
                warnings.append(item.get("message", ""))
                continue  # CLI startup diagnostics; turn.failed still fails the run.
            # 새 CLI에 도구가 추가돼도 도구를 쓴 평가 결과를 합격시키지 않는다.
            if blind and item.get("type") not in ("agent_message", "reasoning"):
                raise SessionError(f"가림 세션에서 도구 이벤트를 받았다: {item.get('type')}")
            if kind == "item.completed" and item.get("type") == "agent_message":
                text = item.get("text", "")
        if kind == "turn.completed":
            warnings.extend(reconnecting)
            reconnecting.clear()
            turns += 1
            for key, value in (event.get("usage") or {}).items():
                if isinstance(value, int):
                    usage[key] = usage.get(key, 0) + value
    if reconnecting:
        raise SessionError(reconnecting[-1])
    if not turns:
        raise SessionError("codex 세션 완료 이벤트가 없다 (출력 중단)")
    if not text.strip():
        raise SessionError("codex 최종 응답이 비어 있다")
    cached = usage.get("cached_input_tokens", 0)
    output = usage.get("output_tokens", 0)
    return {"text": text, "session_id": sid, "turns": turns, "cost_usd": None,
            "usage": {"input_tokens": max(0, usage.get("input_tokens", 0) - cached),
                      "output_tokens": output, "cache_read_input_tokens": cached,
                      "cache_creation_input_tokens": 0},
            "models": {model: output}, "provider": "codex", "warnings": warnings}


def _run(prompt: str, *, blind: bool, cwd: Path | None = None, model: str | None = None,
        timeout: int = 1800, label: str = "", resume: str | None = None,
        schema: dict | None = None, system: str | None = None,
        previous_usage: dict | None = None, images: list[Path] | None = None,
        writable: list[Path] | None = None) -> dict:
    """가림 실행은 임시 cwd, 저작 실행은 주어진 workspace에서 수행한다."""
    selected = model_name(model)
    if resume and previous_usage is None:
        raise SessionError("Codex 세션 재개에는 이전 응답의 session_usage가 필요하다")
    argv = []
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="studyez-codex-", ignore_cleanup_errors=True) as tmp:
        work = Path(tmp) if blind else Path(cwd).resolve()
        # 임시 평가 폴더에서 프로젝트 설정을 허용하지 않는다.
        if blind:
            argv += ["-c", f'projects.{json.dumps(work.as_posix())}.trust_level="untrusted"']
        if system:
            instructions = Path(tmp) / "instructions.md"
            instructions.write_text(system, encoding="utf-8")
            argv += ["-c", f"model_instructions_file={json.dumps(instructions.as_posix())}"]
        if schema is not None:
            schema_file = Path(tmp) / "schema.json"
            schema_file.write_text(json.dumps(schema), encoding="utf-8")
            argv += ["--output-schema", str(schema_file)]
        for image in images or []:argv += ['--image',str(Path(image).resolve())]
        argv += ["-"]
        for provider in (PROVIDER, BUILT_IN_PROVIDER):
            try:
                proc = run_process(command(model=selected, blind=blind, resume=resume, writable=writable, provider=provider) + argv,
                                   input=prompt, cwd=work, timeout=timeout,
                                   capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=child_env())
            except subprocess.TimeoutExpired as cause:
                raise SessionError(f"{label or '세션'}: {timeout}초 안에 끝나지 않았다") from cause
            except OSError as cause:
                raise SessionError(f"{label or '세션'}: codex 실행 실패: {cause}") from cause
            # The CLI refuses the resume before any model call; nothing was asked or counted.
            if not (resume and proc.returncode and PROVIDER_MISMATCH in (proc.stdout or "") + (proc.stderr or "")):
                break
    if proc.returncode:
        tail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-2000:]
        raise SessionError(f"{label or '세션'}: codex가 {proc.returncode}로 끝났다\n{tail}")
    try:
        info = parse_events(proc.stdout, model=selected, blind=blind)
    except SessionError as cause:
        raise SessionError(f"{label or '세션'}: {cause}") from cause
    # CLI 0.160.0의 turn.completed.usage는 재개한 세션의 누적값이다.
    # 단계마다 그대로 원장에 더하면 ①을 ②·수선에서 거듭 센다.
    info["session_usage"] = dict(info["usage"])
    if resume:
        if any(value < previous_usage.get(key, 0) for key, value in info["usage"].items()):
            raise SessionError("Codex 재개 사용량이 이전 누적값보다 작다. CLI 사용량 형식을 확인해라")
        info["usage"] = {key: value - previous_usage.get(key, 0)
                         for key, value in info["usage"].items()}
        info["models"] = {selected: info["usage"]["output_tokens"]}
    info["duration_ms"] = round((time.monotonic() - started) * 1000)
    return info


def run(prompt: str, *, blind: bool, cwd: Path | None = None, model: str | None = None,
        timeout: int = 1800, label: str = '', resume: str | None = None,
        schema: dict | None = None, system: str | None = None,
        previous_usage: dict | None = None, images: list[Path] | None = None,
        writable: list[Path] | None = None) -> dict:
    selected = model_name(model)
    started = time.monotonic()
    claude = provider(selected) == "claude"
    request = {'cwd': str(Path(cwd).resolve()) if cwd else '', 'model': selected,
               'prompt': prompt, 'blind': blind, 'resume': resume, 'schema': schema, 'system': system,
               'images': [__import__('hashlib').sha256(Path(p).read_bytes()).hexdigest()for p in images or []]}
    limit = claude_slot_limit() if claude else slot_limit()
    def waiting():
        print(f"── {'Claude' if claude else 'Codex'} 동시 실행 한도({limit}) 대기: {label or '세션'}", flush=True)
    try:
        # The slot is taken before the time limit starts: waiting for a free slot is not model time.
        with exclusive(request), slot(limit, waiting=waiting, pool='claude' if claude else 'slots'):
            if claude:
                from . import claude as claude_cli  # `claude-…` 모델만 이 실행기로 간다
                info = claude_cli.run(prompt, blind=blind, cwd=cwd, model=selected, timeout=timeout, label=label,
                                      resume=resume, schema=schema, system=system, previous_usage=previous_usage,
                                      images=images, writable=writable)
            else:
                info = _run(prompt, blind=blind, cwd=cwd, model=selected, timeout=timeout, label=label,
                            resume=resume, schema=schema, system=system, previous_usage=previous_usage,images=images,
                            writable=writable)
    except AlreadyRunning as cause:
        telemetry.record(status='duplicate-blocked', model=selected, label=label, cwd=cwd,
                         prompt=prompt, seconds=time.monotonic()-started, usage={})
        raise SessionError(str(cause)) from cause
    except BaseException:
        telemetry.record(status='failed', model=selected, label=label, cwd=cwd,
                         prompt=prompt, seconds=time.monotonic()-started)
        raise
    telemetry.record(status='completed', model=selected, label=label, cwd=cwd, prompt=prompt,
                     seconds=time.monotonic()-started, usage=info['usage'], session_id=info['session_id'])
    return info
