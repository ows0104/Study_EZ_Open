"""학번 프로필(runner/profile.py). runs 폴더 하나에 러너 하나, 러너 하나에 학번 하나.

지키는 것: 프로필이 없으면 예전 그대로, 프로필이 있으면 자료 폴더·시간표·토큰이 그 학번의 것,
그리고 **프로필이 깨졌을 때 첫 학번의 토큰으로 물러나지 않는다**(그러면 이 학번 강의가 첫 학번에 올라간다).
"""

import argparse
import json
import sqlite3

import pytest

from runner import agent, ahead, blocks, desktop, profile
from runner.cli import DEFAULT_ROOT, main as cli_main
from studyez_contracts.cohorts import FIRST_COHORT


def write_profile(runs, **changes):
    runs.mkdir(parents=True, exist_ok=True)
    token = runs.parent / "token.txt"
    token.write_text("second-token\n", encoding="utf-8")
    table = runs.parent / "timetable.json"
    table.write_text("[]", encoding="utf-8")
    value = {"cohort": "b2", "label": "둘째 학번", "root": str(runs.parent / "drive"),
             "timetable": str(table), "tokenFile": str(token), **changes}
    (runs / profile.NAME).write_text(json.dumps({k: v for k, v in value.items() if v is not None}), encoding="utf-8")
    return value


def arguments(runs, **given):
    return argparse.Namespace(**{"runs": str(runs), "root": str(DEFAULT_ROOT), "timetable": None, "token": None,
                                 "api": None, **given})


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """프로필 적용은 이 프로세스의 환경을 바꾼다. 검사가 끝나면 되돌려 다른 검사가 둘째 학번으로 돌지 않게 한다.
    (없는 변수를 delenv만 하면 monkeypatch가 되돌릴 것을 기억하지 않는다. 먼저 세운 뒤 지운다.)"""
    for name in (profile.ENV, "STUDYEZ_CODEX_USAGE_DIR"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)


def test_no_profile_changes_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv(profile.ENV, "left-over")  # 다른 학번 러너에게서 물려받은 환경
    args = arguments(tmp_path / "runs")
    assert profile.apply(args, default_root=str(DEFAULT_ROOT)) is None
    assert (args.root, args.timetable, args.token, args.api) == (str(DEFAULT_ROOT), None, None, None)
    assert profile.cohort() == ""  # 학번 표시가 지워져 첫 학번으로 돈다


def test_profile_supplies_root_timetable_token_and_cohort(tmp_path):
    runs = tmp_path / "runs"
    value = write_profile(runs, api="https://example.invalid", codexUsageDir=str(tmp_path / "usage"))
    args = arguments(runs)
    found = profile.apply(args, default_root=str(DEFAULT_ROOT))
    assert found.cohort == "b2" and found.label == "둘째 학번"
    assert (args.root, args.timetable, args.token, args.api) == (
        value["root"], value["timetable"], "second-token", "https://example.invalid")
    assert profile.cohort() == "b2"
    import os
    assert os.environ["STUDYEZ_CODEX_USAGE_DIR"] == str(tmp_path / "usage")


def test_command_line_values_win_but_environment_token_does_not(tmp_path, monkeypatch):
    runs = tmp_path / "runs"
    write_profile(runs)
    monkeypatch.setenv("STUDYEZ_RUNNER_TOKEN", "first-cohort-token")
    args = arguments(runs, root="D:/explicit", timetable="D:/t.json")
    profile.apply(args, default_root=str(DEFAULT_ROOT))
    assert (args.root, args.timetable) == ("D:/explicit", "D:/t.json")
    assert args.token == "second-token"  # 환경 변수의 토큰은 첫 학번 것일 수 있다
    explicit = arguments(runs, token="given")
    profile.apply(explicit, default_root=str(DEFAULT_ROOT))
    assert explicit.token == "given"


def test_profile_year_sets_this_and_previous_folders(tmp_path):
    """올해 폴더의 기본값은 첫 학번의 해다. 프로필의 year가 없으면 새 학번의 올해 필기를 못 본다."""
    runs = tmp_path / "runs"
    write_profile(runs, year=2027)
    args = arguments(runs, this="2026", prev="2025")
    found = profile.apply(args, default_root=str(DEFAULT_ROOT), default_years=("2026", "2025"))
    assert found.year == 2027 and (args.this, args.prev) == ("2027", "2026")
    explicit = arguments(runs, this="2030", prev="2025")  # 명령줄에 직접 준 해가 먼저다
    profile.apply(explicit, default_root=str(DEFAULT_ROOT), default_years=("2026", "2025"))
    assert (explicit.this, explicit.prev) == ("2030", "2026")
    write_profile(runs)  # year 없는 프로필은 예전 그대로
    plain = arguments(runs, this="2026", prev="2025")
    assert profile.apply(plain, default_root=str(DEFAULT_ROOT), default_years=("2026", "2025")).year == 0
    assert (plain.this, plain.prev) == ("2026", "2025")
    write_profile(runs, year="내년")
    with pytest.raises(profile.ProfileError):
        profile.read(runs)


@pytest.mark.parametrize("damage", [
    lambda runs: (runs / profile.NAME).write_text("{not json", encoding="utf-8"),
    lambda runs: (runs / profile.NAME).write_text("[]", encoding="utf-8"),
    lambda runs: write_profile(runs, tokenFile=None),
    lambda runs: write_profile(runs, cohort=""),
    lambda runs: (runs.parent / "token.txt").unlink(),
    lambda runs: (runs.parent / "token.txt").write_text("\n", encoding="utf-8"),
])
def test_broken_profile_stops_instead_of_falling_back_to_the_first_cohort(tmp_path, damage, monkeypatch, capsys):
    runs = tmp_path / "runs"
    write_profile(runs)
    damage(runs)
    monkeypatch.setenv("STUDYEZ_RUNNER_TOKEN", "first-cohort-token")
    with pytest.raises(profile.ProfileError):
        profile.apply(arguments(runs), default_root=str(DEFAULT_ROOT))
    # 명령 진입점은 아무 일도 하기 전에 2로 끝난다.
    assert cli_main.main(["publish", "아무과목", "--runs", str(runs)]) == 2
    assert "러너 프로필 오류" in capsys.readouterr().out


def timetable_db(path, *, with_cohort=True):
    db = sqlite3.connect(path)
    cohort = ", cohort text" if with_cohort else ""
    db.execute("create table timetable_event (id text, date text, start_time text, slot integer, title text, "
               f"details text, professor text, category text, course text{cohort})")
    rows = [("a1", "2026-10-13", "09:00", 1, "약물의 이해 1", "", "", "lecture", "약물의 이해", FIRST_COHORT),
            ("b2-a1", "2026-10-13", "09:00", 1, "임상의학 1", "", "", "lecture", "임상의학", "b2")]
    for row in rows:
        values = row if with_cohort else row[:-1]
        db.execute(f"insert into timetable_event values ({','.join('?' * len(values))})", values)
    db.commit()
    db.close()
    return path


def test_shared_sqlite_timetable_is_read_per_cohort(tmp_path, monkeypatch):
    source = timetable_db(tmp_path / "studyez.db")
    assert [course for _, course, _ in blocks.read_events(source)] == ["약물의 이해"]
    assert [cell.title for cell in ahead.read_cells(source)] == ["약물의 이해 1"]
    monkeypatch.setenv(profile.ENV, "b2")
    assert [course for _, course, _ in blocks.read_events(source)] == ["임상의학"]
    assert [cell.title for cell in ahead.read_cells(source)] == ["임상의학 1"]


def test_old_sqlite_timetable_without_cohort_column_is_read_whole(tmp_path):
    source = timetable_db(tmp_path / "old.db", with_cohort=False)
    assert sorted(course for _, course, _ in blocks.read_events(source)) == ["약물의 이해", "임상의학"]


def test_agent_reads_the_block_from_its_own_material_root(tmp_path, monkeypatch):
    seen = {}

    def subjects_in_block(root, year, runs, today, timetable):
        seen.update(root=root, runs=runs, timetable=timetable)
        return ["과목"], "블럭"

    monkeypatch.setattr(ahead, "subjects_in_block", subjects_in_block)
    table = tmp_path / "t.json"
    table.write_text("[]", encoding="utf-8")
    worker = agent.Agent(None, tmp_path / "runs", tmp_path, timetable=table, root=tmp_path / "second-drive",
                         announce=lambda *_: None)
    assert worker.sweep_subjects() == (["과목"], "블럭")
    assert seen["root"] == tmp_path / "second-drive" and seen["runs"] == tmp_path / "runs"


def test_window_and_job_helper_follow_the_profile(tmp_path):
    plain, second = tmp_path / "plain" / "runs", tmp_path / "second" / "runs"
    plain.mkdir(parents=True)
    write_profile(second)
    assert desktop.window_title(plain) == desktop.TITLE
    assert desktop.window_title(second) == f"{desktop.TITLE} — 둘째 학번"
    # 프로필 없는 창은 도우미에게 runs를 알리지 않는다(예전 그대로 도우미 옆의 runs를 쓴다).
    assert desktop.JobClient(tmp_path, plain).runs is None
    assert desktop.JobClient(tmp_path, second).runs == second
    # runs 폴더가 체크아웃 밖에 있으면 이 설치본의 코드로 러너를 띄운다.
    assert desktop.code_root(second) == desktop.ROOT
    (plain.parent / "runner").mkdir()
    assert desktop.code_root(plain) == plain.parent


def test_other_cohort_runner_skips_the_solving_set_sweep(tmp_path, monkeypatch):
    """풀이용 족보 자동화는 칸 id에 학번을 안 붙인다. 다른 학번 러너가 돌리면 업로드는 404이고 해설 일꾼만 뜬다."""
    from runner import cycle, jokbo_solve_auto
    called = []
    monkeypatch.setattr(jokbo_solve_auto, "sweep", lambda *a, **k: called.append(a) or [])
    plan = argparse.Namespace(subject="과목", run_id="260101_01", uploads=[],
                              item=argparse.Namespace(title="제목", date="2026-01-01"))
    args = argparse.Namespace(timetable=str(tmp_path / "t.json"), this="2026")

    monkeypatch.setenv(profile.ENV, "b25")
    cycle.sweep_jokbo_solve(args, ["과목"], [plan], tmp_path, tmp_path, "http://x", "t")
    assert called == []

    monkeypatch.setenv(profile.ENV, "")
    cycle.sweep_jokbo_solve(args, ["과목"], [plan], tmp_path, tmp_path, "http://x", "t")
    assert len(called) == 1
