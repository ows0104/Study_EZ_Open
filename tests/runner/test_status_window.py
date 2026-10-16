import tkinter as tk

from runner.status import JobStatus, Snapshot
from runner.status_window import StatusWindow


def test_other_session_cards_remain_visible_when_generator_is_disconnected(tmp_path, monkeypatch):
    # No CIM, subprocess, worker or visible window is needed for this UI contract.
    monkeypatch.setattr(StatusWindow, "request", lambda self: None)
    root = tk.Tk()
    root.withdraw()
    try:
        view = StatusWindow(root, tmp_path, 5)
        jobs = tuple(JobStatus(f"audit/{i}", title, i, "원본 추가 대조",
                               ("CLI 대조 중",), (), 20, "검수 세션")
                     for i, title in [(10, "항생제 원리"), (20, "유전자 표적 항암")])
        view.render(Snapshot(1000, None, None, jobs, ()))
        assert "실행 중 2개" in view.state.cget("text")
        assert "미연결" in view.heartbeat.cget("text")
        assert [card[0].cget("text") for card in view.cards] == ["항생제 원리", "유전자 표적 항암"]
        assert all("CLI 대조 중" in card[1].cget("text") for card in view.cards)
        view.render(Snapshot(1010, 30, 1, jobs[1:], ()))
        assert len(view.cards) == 1 and view.cards[0][0].cget("text") == "유전자 표적 항암"
    finally:
        root.destroy()
