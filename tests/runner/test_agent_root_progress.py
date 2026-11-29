"""Main-Quiz 일감은 생성 폴더의 파일로 단계·예상을 서버에 올린다(2026-11-29).

학생 화면의 「검토·수정 묶음 2/5 · 17:47쯤 끝」이 이 값이다. 옛 덱 로그의 단계 차례로 셈한 값은 Main-Quiz에 안 맞았다.
"""
import json
import os
import time

from runner import agent, status_phases

GID = 'a' * 32


class Client:
    base, token = 'http://test.invalid', 'test'

    def __init__(self):
        self.puts = []

    def call(self, method, path, body=None):
        self.puts.append(body)
        return {'job': {'cancelRequested': False}}


def touch(folder, relative, at):
    path = folder / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{}', encoding='utf-8')
    os.utime(path, (at, at))


def worker(tmp_path):
    said = []
    runner = agent.Agent(Client(), tmp_path, tmp_path, announce=said.append)
    runner._root_typical = ({0: 900, 1: 600, 2: 600, 'review': 1800, 'batch': 750, 'batches': 3,
                             'late': 240, 4: 180, 5: 60}, time.monotonic() + 600)
    return runner, said


def job():
    return agent.Job(7, '생식성장발달 1', '261130_02', kind=agent.BANK, root_generation_id=GID)


def test_reports_the_step_once_then_only_the_estimate(tmp_path):
    runner, said = worker(tmp_path)
    folder = tmp_path / '_root-generation' / GID
    start = time.time() - 50 * 60
    touch(folder, 'front/map/input.json', start)
    touch(folder, 'generation/normalize.json', start + 15 * 60)
    touch(folder, 'generation/v4-add-0.input.json', start + 25 * 60)
    touch(folder, 'generation/v4-review-0-0.input.json', start + 35 * 60)
    (folder / 'generation/ledger.json').write_text(json.dumps(
        {'batchPhases': [{'phase': 'item-review', 'mode': 'sequential', 'batches': 4}]}), encoding='utf-8')
    now = start + 40 * 60
    runner.root_report(job(), start, now)
    runner.root_report(job(), start, now + 20)
    first, second = runner.client.puts
    assert first['stage'] == '검토·수정 묶음 1/4' and (first['stageIndex'], first['stageTotal']) == (4, 10)
    assert first['etaSeconds'] == (750 - 300) + 3 * 750 + 240 + 180 + 60
    assert 'stage' not in second and second['etaSeconds'] == first['etaSeconds'] - 20  # step clock untouched
    assert sum('검토·수정 묶음 1/4' in line for line in said) == 1


def test_before_the_folder_exists_only_a_heartbeat_goes_out(tmp_path):
    runner, _ = worker(tmp_path)
    runner.root_report(job(), time.time(), time.time())
    assert runner.client.puts == [{}]


def test_a_failing_estimate_never_stops_the_build(tmp_path, monkeypatch):
    runner, said = worker(tmp_path)
    (tmp_path / '_root-generation' / GID).mkdir(parents=True)
    def broken(*args):
        raise ValueError('bad file')
    monkeypatch.setattr(status_phases, 'progress', broken)
    answer = runner.root_report(job(), time.time(), time.time())
    assert answer == {'job': {'cancelRequested': False}} and runner.client.puts == [{}]
    assert any('진행 예상을 못 셌다' in line for line in said)


def test_no_sample_sends_zero_so_the_site_shows_no_time(tmp_path):
    runner, _ = worker(tmp_path)
    runner._root_typical = ({}, time.monotonic() + 600)
    folder = tmp_path / '_root-generation' / GID
    start = time.time()
    touch(folder, 'front/map/input.json', start)
    runner.root_report(job(), start, start + 60)
    assert runner.client.puts[0]['etaSeconds'] == 0 and runner.client.puts[0]['stage'] == '지도·포인트'
