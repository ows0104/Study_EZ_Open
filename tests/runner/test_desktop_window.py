import time
import tkinter as tk
from dataclasses import replace

import pytest

from runner import desktop, desktop_control as control
from runner.status import Snapshot, JobStatus
from runner.status_phases import Progress


class Client:
    next_read = 0

    def __init__(self):
        self.calls = []

    def call(self, action, row=None):
        self.calls.append((action, row))
        return {}

    def read(self):
        return {}, 0, ''


@pytest.fixture(scope='module')
def tk_root():
    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def window(tmp_path, monkeypatch, tk_root):
    root = tk_root
    monkeypatch.setattr(root, 'after', lambda *args: None)
    monkeypatch.setattr(desktop.DesktopWindow, 'request', lambda self: None)
    client, starts, asked = Client(), [], []
    def choose(title, body, options):
        asked.append((title, [option[0] for option in options]))
        return choose.answer
    choose.answer = ''
    view = desktop.DesktopWindow(root, tmp_path, client=client, start_agent=lambda: starts.append(True), choose=choose)
    view.asked, view.answer = asked, choose
    yield view, client, starts
    for child in root.winfo_children():
        child.destroy()


def snapshot(agent=10):
    rows = [dict(subject='감염과 면역', runId='261102_01', title='항원과 항체', date='2026-11-02',
                 kind=kind, label=label, state='ready', ready=True, reason='', stage='', choice='', jobId=None)
            for kind, label in [('pre', '예습'), ('bank', '복습')]]
    return Snapshot(time.time(), agent, 1, (), (), queue={'tasks': rows}, queue_checked_at=time.time())


def finish(view):
    message = view.actions.get(timeout=3)
    view.actions.put(message)
    view.desktop_tick()


def pick(view, row):
    view.lecture_table.selection_set(view.row_id(row))
    view.on_select()


def test_selected_lecture_kind_is_the_only_action_target(window):
    view, client, starts = window
    value = snapshot()
    view.render(value)
    row = value.queue['tasks'][1]
    pick(view, row)
    view.lecture_buttons['start'].invoke()
    finish(view)
    assert client.calls == [('start', row)]
    assert starts == [True]
    assert not view.auto.pending


def test_no_input_starts_once_at_the_deadline(window, monkeypatch):
    view, client, starts = window
    view.render(snapshot(agent=None))
    deadline = view.auto.deadline
    monkeypatch.setattr(desktop.time, 'monotonic', lambda: deadline - .001)
    view.desktop_tick()
    assert client.calls == []
    monkeypatch.setattr(desktop.time, 'monotonic', lambda: deadline)
    view.desktop_tick()
    finish(view)
    view.desktop_tick()
    assert client.calls == [('auto', None)]
    assert starts == [True]


def test_cancel_at_deadline_prevents_all_auto_work(window, monkeypatch):
    view, client, starts = window
    view.render(snapshot())
    view.cancel_auto.invoke()
    monkeypatch.setattr(desktop.time, 'monotonic', lambda: view.auto.deadline + 1000)
    view.desktop_tick()
    assert client.calls == starts == []


def test_unknown_server_state_never_autostarts(window, monkeypatch):
    view, client, _ = window
    monkeypatch.setattr(desktop.time, 'monotonic', lambda: view.auto.deadline + 1)
    view.desktop_tick()
    assert not view.auto.pending
    assert client.calls == []
    assert '보류' in view.status_message


def test_close_before_any_reading_neither_asks_nor_stops_the_runner(window, monkeypatch):
    view, client, starts = window
    monkeypatch.setattr(view.root, 'destroy', lambda: None)
    view.close()
    assert not view.auto.pending and view.closed
    assert client.calls == starts == view.asked == []
    assert not control.stopping(view.runs)


def test_global_pause_disables_start_and_survives_reopen(window):
    view, client, starts = window
    with control.locked(view.runs):
        control.write(view.runs, dict(paused=True, jobs={}))
    view.render(snapshot(agent=None))
    pick(view, view.task_rows[0])
    view.desktop_tick()
    assert not view.auto.pending
    assert view.power == 'off' and view.power_button.cget('text') == '러너 켜기'
    assert view.lecture_buttons['start'].cget('state') == 'disabled'


def test_stop_is_not_shown_as_acknowledged_while_worker_is_running(window):
    view, _, _ = window
    value = snapshot()
    row = value.queue['tasks'][0]
    row.update(state='running', choice='stopped')
    view.render(value)
    assert desktop.state_label(row) == '중지 확인 중'
    assert view.section_rows['running'] == [row]


def test_client_failure_is_visible_without_automatic_retry(window):
    view, client, starts = window
    def fail(*args):
        raise ValueError('필수 자료가 없습니다.')
    client.call = fail
    view.perform('auto')
    finish(view)
    assert '필수 자료' in view.status_message
    assert not view.auto.pending
    assert starts == []


def test_other_sessions_work_from_a_previous_block_stays_off_the_first_screen(window):
    view, _, _ = window
    value = snapshot()
    value = replace(value, jobs=(JobStatus('batch/261002_01', '옛 약리학', 2, '복습', ('보류',), (), 1, owner='일괄 작업'),),
                    batches=(dict(label='옛 기록', done=[dict(runId='261002_01', title='옛 완료', stage='완료')]),))
    view.render(value)
    assert len(view.task_rows) == 2
    assert view.cards == [] and view.tiles['running'].cget('text') == '0'
    assert view.full_snapshot.batches  # retained for history, never removed


def test_history_page_saves_a_copy_groups_by_subject_and_starts_nothing(window):
    view, client, starts = window
    view.render(snapshot())
    records = [dict(id=n, subject='약리학', runId='261002_01', kind='bank', state=state, stage='', message=f'기록 {n}',
                    title='옛 약리학', date='2026-10-02', createdAt='2026-10-02T01:00:00+00:00', startedAt='',
                    finishedAt='', updatedAt='') for n, state in [(1, 'failed'), (2, 'done')]]
    client.call = lambda action, row=None: client.calls.append((action, row)) or dict(
        records=records, scopeKeys=[dict(subject='감염과 면역', runId='261102_01')], scopeInfo={})
    view.show('history')
    deadline = time.time() + 5
    while view.history_results.empty() and time.time() < deadline:
        time.sleep(.02)
    view.desktop_tick()
    assert client.calls == [('history', None)] and starts == []
    assert view.history_state == 'loaded' and not view.auto.pending
    assert list((view.runs / '_history' / 'runner').glob('history-*.json'))
    groups = view.history_table.get_children()
    assert len(groups) == 1 and '약리학' in view.history_table.item(groups[0], 'text')
    lecture, = view.history_table.get_children(groups[0])
    values = view.history_table.item(lecture, 'values')
    assert values[1] == '완료' and values[3] == '2번'  # latest result, both tries counted once


def test_maintenance_reopen_does_not_rearm_auto_start(window):
    view, client, _ = window
    view.closed = True
    other = desktop.DesktopWindow(view.root, view.runs, client=client, start_agent=lambda: None, auto_start=False)
    assert not other.auto.pending and client.calls == []


def test_history_page_has_no_execution_or_edit_controls(window):
    view, _, _ = window
    def descendants(widget):
        return [child for item in widget.winfo_children() for child in [item, *descendants(item)]]
    widgets = descendants(view.pages['history'])
    assert [w.cget('text') for w in widgets if isinstance(w, tk.Button)] == ['불러오기']
    assert all(w.cget('state') == 'disabled' for w in widgets if isinstance(w, tk.Text))


def flow_rows():
    def row(run_id, state, date, kind='bank', **extra):
        return dict(subject='감염과 면역', runId=run_id, title=f'강의 {run_id}', date=date, kind=kind,
                    label='복습' if kind == 'bank' else '예습', state=state, ready=state != 'unavailable',
                    reason='', stage='', jobId=None, **{'choice': '', **extra})
    return [row('261101_01', 'ready', '2026-11-01'), row('261101_02', 'unavailable', '2026-11-01'),
            row('261102_01', 'queued', '2026-11-02'), row('261102_02', 'queued', '2026-11-02'),
            row('261103_01', 'running', '2026-11-03'),
            row('261104_01', 'done', '2026-11-04'), row('261105_01', 'failed', '2026-11-05', message='검수 실패'),
            row('261103_02', 'failed', '2026-11-03'), row('261106_01', 'held', '2026-11-06', choice='stopped')]


def test_rows_split_into_flow_sections_in_display_order():
    rows = flow_rows()
    waiting = [dict(runId='261102_02', kind='bank'), dict(runId='261102_01', kind='bank')]
    found = desktop.sections(rows, waiting)
    ids = {key: [r['runId'] for r in value] for key, value in found.items()}
    assert ids['choose'] == ['261101_01', '261101_02', '261106_01']
    assert ids['queue'] == ['261102_02', '261102_01']  # server order, not date
    assert ids['running'] == ['261103_01']
    assert ids['finished'] == ['261105_01', '261103_02', '261104_01']  # failures first, newest first


def flow_snapshot(agent=10):
    rows = flow_rows()
    waiting = [dict(id=n, subject='감염과 면역', runId=run, kind='bank') for n, run in [(2, '261102_02'), (1, '261102_01')]]
    return Snapshot(time.time(), agent, 1, (), (), queue={'tasks': rows, 'waiting': waiting}, queue_checked_at=time.time())


def buttons(view, action, run_id):
    return [button for button, kind, key in view.row_buttons if kind == action and (view.task(key) or {}).get('runId') == run_id]


def test_first_page_counts_and_offers_each_line_only_its_actions(window):
    view, client, _ = window
    view.render(flow_snapshot())
    assert view.tiles['queue'].cget('text') == '2' and view.tiles['attention'].cget('text') == '2'
    assert view.queue_count.cget('text') == '2'
    stop, = buttons(view, 'stop', '261102_02')
    assert stop.cget('state') == 'normal' and not buttons(view, 'start', '261102_02')
    restart, = buttons(view, 'start', '261105_01')
    assert restart.cget('state') == 'normal' and not buttons(view, 'stop', '261105_01')
    stop.invoke()
    finish(view)
    assert client.calls == [('stop', view.task(view.row_id(view.section_rows['queue'][0])))]


def test_lecture_filter_narrows_the_list_and_keeps_counts(window):
    view, _, _ = window
    view.render(flow_snapshot())
    assert len(view.lecture_table.get_children()) == 9
    assert view.lecture_chips['attention'][0].cget('text') == '확인 필요 2'
    view.set_filter('lectures', 'attention')
    shown = [view.task(key)['runId'] for key in view.lecture_table.get_children()]
    assert shown == ['261105_01', '261103_02']


def test_lecture_detail_shows_when_it_was_tried_and_its_log_tail(window):
    view, client, _ = window
    (view.runs / 'agent.261105_01.log').write_text('── 검수\n마지막 오류 줄\n', encoding='utf-8')
    value = flow_snapshot()
    failed = next(r for r in value.queue['tasks'] if r['runId'] == '261105_01')
    failed.update(attemptCount=3, attempts=[
        dict(id=9, state='failed', origin='button', by='kim', createdAt='2026-11-05T01:00:00+00:00',
             startedAt='2026-11-05T01:05:00+00:00', finishedAt='2026-11-05T02:15:00+00:00', updatedAt='', message=''),
        dict(id=4, state='canceled', origin='auto', by='', createdAt='2026-11-04T03:00:00+00:00', startedAt='',
             finishedAt='', updatedAt='', message='')])
    view.render(value)
    pick(view, failed)
    text = view.result_log.get('1.0', 'end')
    assert '마지막 오류 줄' in text and '검수 실패' in text
    assert '시도 기록 3번 (최근 2번)' in text and '요청 (kim)' in text and '1시간 10분 걸림' in text
    assert '요청 (자동)' in text and '취소' in text
    assert '3번째' in view.lecture_table.item(view.row_id(failed), 'values')[4]
    assert view.lecture_buttons['start'].cget('state') == 'normal'
    done = next(r for r in view.task_rows if r['state'] == 'done')
    pick(view, done)
    assert '로컬 로그가 없습니다' in view.result_log.get('1.0', 'end')
    assert view.lecture_buttons['start'].cget('state') == 'disabled'


def test_running_card_offers_stop_for_its_lecture(window):
    view, client, _ = window
    value = flow_snapshot()
    value = replace(value, jobs=(JobStatus('261103_01', '강의 261103_01', 5, '복습', ('검토',), (), 1, subject='감염과 면역'),))
    view.render(value)
    button, action, key, run_id = next(entry for entry in view.card_buttons if entry[1] == 'stop')
    assert run_id == '261103_01' and button.cget('state') == 'normal'
    button.invoke()
    finish(view)
    assert client.calls == [('stop', view.section_rows['running'][0])]


# ── 러너 켜기 · 끄기 ────────────────────────────────────────────────────
def test_turning_off_an_idle_runner_only_asks_it_to_leave(window):
    view, client, starts = window
    view.render(snapshot())
    assert view.power == 'on' and view.power_button.cget('text') == '러너 끄기'
    view.power_button.invoke()
    finish(view)
    assert control.stopping(view.runs) and not control.read(view.runs).get('paused')
    assert client.calls == starts == view.asked == []
    assert view.power == 'stopping' and view.power_button.cget('text') == '끄기 취소'
    view.power_button.invoke()
    finish(view)
    assert not control.stopping(view.runs)


def working_snapshot():
    value = flow_snapshot()
    return replace(value, jobs=(JobStatus('261103_01', '강의 261103_01', 5, '복습', ('검토',), (), 1, subject='감염과 면역'),))


def test_turning_off_while_working_asks_how_and_finishing_does_not_touch_the_job(window):
    view, client, _ = window
    view.render(working_snapshot())
    view.power_button.invoke()                    # dismissed
    assert view.asked == [('러너 끄기', ['off-finish', 'off-now'])] and not control.stopping(view.runs)
    view.answer.answer = 'off-finish'
    view.power_button.invoke()
    finish(view)
    assert control.stopping(view.runs) and not control.read(view.runs).get('paused')
    assert client.calls == []                     # no pause, no stop, no cancel sent anywhere


def test_stopping_now_pauses_running_work_before_the_runner_leaves(window):
    view, client, _ = window
    view.render(working_snapshot())
    view.answer.answer = 'off-now'
    view.power_button.invoke()
    finish(view)
    assert client.calls == [('pause', None)] and control.stopping(view.runs)


def test_turning_on_resumes_what_stop_now_held_and_starts_the_runner(window):
    view, client, starts = window
    with control.locked(view.runs):
        control.write(view.runs, dict(paused=True, stopping=True, jobs={}))
    view.render(snapshot(agent=None))
    view.desktop_tick()
    assert view.power == 'off' and not view.auto.pending    # left off: opening the window does not turn it on
    view.power_button.invoke()
    finish(view)
    assert client.calls == [('resume', None)] and starts == [True]
    assert not control.stopping(view.runs)


def test_off_runner_blocks_lecture_start_until_it_is_turned_on(window):
    view, _, _ = window
    control.set_stopping(view.runs, True)
    value = snapshot(agent=None)
    view.render(value)
    pick(view, value.queue['tasks'][0])
    assert view.lecture_buttons['start'].cget('state') == 'disabled'
    control.set_stopping(view.runs, False)
    view.update_buttons()
    assert view.lecture_buttons['start'].cget('state') == 'normal'


def test_closing_while_the_runner_is_on_asks_once_and_obeys(window, monkeypatch):
    view, client, _ = window
    destroyed = []
    monkeypatch.setattr(view.root, 'destroy', lambda: destroyed.append(True))
    view.render(snapshot())
    view.close()                                   # dismissed: stay open, runner untouched
    assert view.asked[-1] == ('프로그램 닫기', ['off', 'leave']) and not destroyed and not view.closed
    view.answer.answer = 'leave'
    view.close()
    assert destroyed == [True] and not control.stopping(view.runs)
    view.closed, view.answer.answer = False, 'off'
    view.close()
    assert control.stopping(view.runs) and client.calls == []


# ── 실행 카드 · 요청 현황 ───────────────────────────────────────────────
def request(number, run_id, state, by='', origin='button', **extra):
    return {**dict(id=number, subject='생식성장발달 1', runId=run_id, kind='bank', state=state, origin=origin, by=by,
                   title=f'강의 {run_id}', date='2026-11-30', stage='', message='', force=False, resumeAt='',
                   createdAt='2026-11-29T05:00:00+00:00', updatedAt='2026-11-29T06:00:00+00:00', startedAt='',
                   finishedAt='', elapsedSeconds=0, etaSeconds=0, rootGeneration=''), **extra}


def board(now):
    requests = [
        request(5, '261130_05', 'done', 'kim', startedAt='2026-11-29T05:10:00+00:00', finishedAt='2026-11-29T06:20:00+00:00'),
        request(4, '261130_04', 'queued', '', 'auto'),
        request(3, '261130_03', 'queued', 'lee'),
        request(2, '261130_02', 'running', '', 'auto', etaSeconds=600, elapsedSeconds=300,
                startedAt='2026-11-29T07:25:00+00:00'),
        request(1, '261130_01', 'running', 'kim', elapsedSeconds=1800, rootGeneration='a' * 32,
                startedAt='2026-11-29T07:00:00+00:00')]
    waiting = [dict(id=3, subject='생식성장발달 1', runId='261130_03', kind='bank'),
               dict(id=4, subject='생식성장발달 1', runId='261130_04', kind='bank')]
    jobs = (JobStatus('261130_01', '261130_01', 7, '퀴즈 생성 · 검수', ('v4-add-1',), (), 1,
                      subject='생식성장발달 1', generation='a' * 32),)
    return Snapshot(now, 10, 1, jobs, (), queue=dict(tasks=[], requests=requests, waiting=waiting), queue_checked_at=now)


def test_running_cards_say_who_asked_where_it_is_and_when_it_ends():
    now = time.time()
    value = board(now)
    phase = {'261130_01': (Progress(2, 300, 1500, False), 1800)}
    local, server = desktop.running_cards(value, value.queue, phase, {})
    assert (local['title'], local['kind'], local['by'], local['phase']) == ('강의 261130_01', 'Main-Quiz', 'kim', 2)
    assert local['finish'] == now + 1500 and '25분 남음' in local['note']
    assert '요청 kim' in desktop.card_meta(local, now) and '30분 경과' in desktop.card_meta(local, now)
    assert server['owner'] == '서버 러너' and server['by'] == '자동' and server['remaining'] == 600
    late, _ = desktop.running_cards(value, value.queue, {'261130_01': (Progress(3, 2400, 900, True), 1800)}, {3: 1500})
    assert late['late'] and '평소보다 길어지는 중' in late['note']
    unknown, _ = desktop.running_cards(value, value.queue, {'261130_01': (Progress(1, 60, None, False), 1800)}, {})
    assert unknown['finish'] is None and unknown['fraction'] is None  # no sample, no invented number


def test_request_rows_list_everyone_in_running_then_claim_order(window):
    view, _, _ = window
    now = time.time()
    value = board(now)
    view.render(value, {'261130_01': (Progress(2, 300, 1500, False), 1800)})
    rows = view.requests
    assert [row['id'] for row in rows] == [1, 2, 3, 4, 5]
    by_id = {row['id']: row['values'] for row in rows}
    assert by_id[1][1] == 'kim' and by_id[1][4] == 'Main-Quiz' and '추가 출제' in by_id[1][7] and '25분 남음' in by_id[1][7]
    assert by_id[2][1] == '자동' and '10분 남음' in by_id[2][7]
    assert by_id[3][7] == '차례 1번째' and by_id[4][7] == '차례 2번째'
    assert '1시간 10분 걸림' in by_id[5][7]
    assert view.request_chips['people'][0].cget('text') == '사람이 요청 3'
    view.set_filter('requests', 'people')
    assert view.request_table.get_children() == ('1', '3', '5')
    assert view.tiles['running'].cget('text') == '2' and view.tiles['queue'].cget('text') == '2'


def test_waiting_line_outside_the_block_can_move_but_not_stop_or_cancel(window):
    view, _, _ = window
    view.render(board(time.time()))
    rows = view.waiting_rows()
    assert [row['title'] for row in rows] == ['강의 261130_03', '강의 261130_04']
    assert all(row['key'] == '' for row in rows) and 'lee' in rows[0]['meta'] and '자동' in rows[1]['meta']
    assert {action for _, action, _ in view.row_buttons} == {'move'}  # stop/cancel cover this block only


def test_when_reads_as_today_yesterday_or_a_date():
    from datetime import datetime
    now = datetime(2026, 11, 29, 17, 0).timestamp()
    stamp = lambda *parts: datetime(*parts).astimezone().isoformat()
    assert desktop.when(stamp(2026, 11, 29, 9, 5), now) == '오늘 09:05'
    assert desktop.when(stamp(2026, 11, 28, 23, 40), now) == '어제 23:40'
    assert desktop.when(stamp(2026, 11, 3, 8, 0), now) == '11-03 08:00'
    assert desktop.when('', now) == '' and desktop.when(None, now) == ''
    assert desktop.plain('사람이 멈췄다. 그대로 뒀다 (로그: C:\\runs\\agent.log)') == '사람이 멈췄다. 그대로 뒀다'


def test_window_stays_inside_the_screen_work_area():
    from runner import desktop_ui as ui
    # 2880x1800 screen at 200% with a 96px taskbar: the wanted 2360x1560 does not fit under the title bar.
    width, height, left, top = ui.place((2360, 1560), (0, 0, 2880, 1704), (32, 80))
    assert (width, height) == (2360, 1560) and top + height + 80 <= 1704 and left + width + 32 <= 2880
    width, height, left, top = ui.place((2360, 1560), (0, 0, 2880, 1500), (32, 80))
    assert height == 1420 and top == 0 and left >= 0
    assert ui.place((2360, 1560), (100, 50, 1200, 800), (32, 80)) == (1168, 720, 100, 50)


def test_waiting_lines_move_to_the_front_or_back_through_the_server(window):
    view, client, _ = window
    view.render(board(time.time()))
    moves = [(button, flag) for button, action, flag in view.row_buttons if action == 'move']
    texts = [button.cget('text') for button, _ in moves]
    assert texts == ['맨 뒤', '맨 앞', '맨 뒤', '맨 앞']        # two waiting lines, both outside the block
    states = [button.cget('state') for button, _ in moves]
    assert states == ['normal', 'disabled', 'disabled', 'normal']  # first has no front, last no back
    moves[3][0].invoke()                                       # second line → front
    finish(view)
    assert client.calls == [('move', {'jobId': 4, 'to': 'front'})]
    assert view.status_message == '대기 순서를 바꿨습니다.'


def test_a_single_waiting_line_offers_no_move(window):
    view, _, _ = window
    value = board(time.time())
    value.queue['waiting'] = value.queue['waiting'][:1]
    view.render(value)
    assert not [b for b, action, _ in view.row_buttons if action == 'move']


def test_the_icon_file_ships_with_every_taskbar_size():
    from runner import desktop
    data = desktop.ICON.read_bytes()
    assert data[:4] == b'\x00\x00\x01\x00'
    count = int.from_bytes(data[4:6], 'little')
    sizes = {data[6 + 16 * i] or 256 for i in range(count)}
    assert {16, 24, 32, 48, 256} <= sizes


@pytest.mark.skipif(desktop.os.name != 'nt', reason='Windows taskbar icons')
def test_taskbar_gets_the_icon_at_this_screens_own_sizes(window):
    view, _, _ = window
    assert len(desktop.set_window_icons(view.root, desktop.ICON)) == 2  # big and small, both loaded from the .ico


def test_running_card_names_the_time_sized_step_and_its_number():
    now = time.time()
    value = board(now)
    step = Progress(3, 300, 1500, False, '검토·수정 묶음 2/5', 5, 11, 780)
    card, _ = desktop.running_cards(value, value.queue, {'261130_01': (step, 1800)}, {})
    assert card['note'].startswith('검토·수정 묶음 2/5 (5/11단계) · 약 25분 남음')
    late = Progress(3, 1200, 900, True, '검토·수정 묶음 2/5', 5, 11, 780)
    card, _ = desktop.running_cards(value, value.queue, {'261130_01': (late, 1800)}, {})
    assert '평소보다 길어지는 중' in card['note'] and '평소 13분' in card['note']
