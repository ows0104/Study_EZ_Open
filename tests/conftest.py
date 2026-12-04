"""Shared test defaults."""
import pytest


@pytest.fixture(autouse=True)
def per_round_medical_review(monkeypatch):
    """The fixtures and assertions written before medical-final/1 describe the per-round medical review,
    which ledgers created earlier still follow. Tests of the final-once review opt in
    (tests/quizbank/test_medical_final.py sets MEDICAL_FINAL back to True)."""
    try:
        import quizbank.connection_generate_v2 as g2
    except Exception:  # suites that never import the generator
        return
    monkeypatch.setattr(g2, 'MEDICAL_FINAL', False)


@pytest.fixture
def before_scopes(monkeypatch):
    """A ledger made before goal-scope/1 and add-scope/1 (docs/changes/2026-11-29-points-never-dropped): existence and
    reverse goals for every question, two add rounds, every added question kept."""
    from quizbank import connection_generate_v4 as gen
    current = gen.Stages

    class Before(current):
        def __init__(self, *a, fresh=None, **kw):
            super().__init__(*a, fresh={k: v for k, v in (fresh or {}).items() if k not in ('goalScope', 'addScope')}, **kw)
    monkeypatch.setattr(gen, 'Stages', Before)


@pytest.fixture(autouse=True)
def no_real_pwsh_probe(monkeypatch):
    """`codex.child_env()` would start a real `codex sandbox` to look for PowerShell 7 on a Windows machine
    that has one. Tests start from "none found"; tests of the probe reset it (tests/studyez_llm/test_codex.py)."""
    try:
        from studyez_llm import codex
    except Exception:
        return
    monkeypatch.setattr(codex, '_pwsh_dir', None)
