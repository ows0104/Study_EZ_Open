import json
import os
from pathlib import Path

from runner import status_phases as phases


def touch(folder: Path, relative: str, at: float):
    path = folder / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{}', encoding='utf-8')
    os.utime(path, (at, at))


def test_stage_names_map_to_plain_phases():
    assert phases.phase_of('front/map/model-response.json') == 0
    assert phases.phase_of('generation/normalize.json') == 1
    assert phases.phase_of('generation/v4-coverage-1-0.json') == 1
    assert phases.phase_of('generation/v4-map-check-0.json') == 1
    assert phases.phase_of('generation/v4-add-0.json') == 2
    assert phases.phase_of('generation/v4-review-2-1.json') == 3
    assert phases.phase_of('generation/v4-coverage-fix-3-0.json') == 3
    assert phases.phase_of('generation/v4-fix-context-0.json') == 3
    assert phases.phase_of('generation/v4-context-0.json') == 4
    assert phases.phase_of('generation/medical-0.json') == 4
    assert phases.phase_of('generation/result.json') == 5
    assert phases.phase_of('published.json') == 5
    assert phases.phase_of('generation/evidence/x.json') is None
    assert phases.phase_of('generation/ledger.json') is None


def finished_run(folder, t0, minutes, batches=2, mode='sequential', late_at=None):
    """minutes: start of map, normalize, add, review, medical, result, then publish (offsets in minutes)."""
    names = ['front/map/input.json', 'generation/normalize.json', 'generation/v4-add-0.input.json',
             'generation/v4-review-0-0.input.json', 'generation/medical-0.input.json', 'generation/result.json']
    for name, offset in zip(names, minutes):
        touch(folder, name, t0 + offset * 60)
    touch(folder, 'published.json', t0 + minutes[-1] * 60)
    if late_at is not None:
        touch(folder, 'generation/v4-supplement-late.input.json', t0 + late_at * 60)
    ledger(folder, mode, batches, t0 + minutes[3] * 60)


def ledger(folder, mode, batches, at):
    path = folder / 'generation/ledger.json'
    path.write_text(json.dumps({'batchPhases': [{'phase': 'item-review', 'mode': mode, 'batches': batches}]}),
                    encoding='utf-8')
    os.utime(path, (at, at))


def test_durations_use_only_complete_runs_and_split_review_by_batch(tmp_path):
    # review 35→59 = 24 min for 2 batches one after another, then a 4-minute closing supplement.
    finished_run(tmp_path / 'a', 10_000, [0, 15, 25, 35, 63, 66, 67], batches=2, late_at=59)
    finished_run(tmp_path / 'b', 20_000, [0, 20, 30, 40, 70, 73, 74], batches=2, late_at=66)
    finished_run(tmp_path / 'c', 30_000, [0, 15, 25, 35, 55, 58, 59], batches=4, mode='parallel', late_at=50)
    # A backfill skips the map: it must not teach that phases take no time.
    finished_run(tmp_path / 'backfill', 40_000, [0, 0.5, 1, 2, 3, 4, 5])
    typical = phases.durations(tmp_path)
    assert typical[0] == 15 * 60 and typical[1] == 600 and typical[2] == 600
    assert typical['batch'] == 12.5 * 60          # (24 + 26) / 2 batches, median of the two serial runs
    assert typical['parallel'] == 15 * 60
    assert typical['late'] == 4 * 60 and typical[4] == 180 and typical[5] == 60
    assert typical['batches'] == 2


def test_review_moves_one_step_per_batch_and_the_end_follows(tmp_path):
    typical = {0: 900, 1: 600, 2: 600, 'review': 1800, 'batch': 750, 'parallel': 900, 'batches': 3,
               'late': 240, 4: 180, 5: 60}
    run, start = tmp_path / 'now', 50_000
    touch(run, 'front/map/input.json', start)
    early = phases.progress(run, start, start + 300, typical)
    assert (early.label, early.index, early.total) == ('지도·포인트', 1, 9)   # 3 batches expected → 9 steps
    assert early.remaining == 600 + 600 + 600 + 1800 + 240 + 180 + 60
    touch(run, 'generation/normalize.json', start + 15 * 60)
    touch(run, 'generation/v4-add-0.input.json', start + 25 * 60)
    touch(run, 'generation/v4-review-0-0.input.json', start + 35 * 60)
    ledger(run, 'sequential', 4, start + 35 * 60)
    touch(run, 'generation/v4-coverage-2-0.input.json', start + 36 * 60)   # a later coverage pass: still review
    touch(run, 'generation/v4-review-1-0.input.json', start + 47 * 60)
    now = start + 50 * 60
    step = phases.progress(run, start, now, typical)
    assert (step.phase, step.label, step.index, step.total) == (3, '검토·수정 묶음 2/4', 5, 10)
    assert step.in_phase == 180 and step.usual == 750
    assert step.remaining == (750 - 180) + 2 * 750 + 240 + 180 + 60 and not step.overrun
    touch(run, 'generation/v4-supplement-late.input.json', start + 90 * 60)
    closing = phases.progress(run, start, start + 92 * 60, typical)
    assert (closing.label, closing.index) == ('마무리 보충', 8) and closing.remaining == 120 + 180 + 60
    touch(run, 'generation/medical-0.input.json', start + 95 * 60)
    medical = phases.progress(run, start, start + 100 * 60, typical)
    assert (medical.label, medical.index, medical.total) == ('의학 검토', 9, 10)
    assert medical.overrun and medical.remaining == 60


def test_batches_side_by_side_are_one_step(tmp_path):
    typical = {0: 900, 1: 600, 2: 600, 'review': 1800, 'batch': 750, 'parallel': 900, 'batches': 3,
               'late': 240, 4: 180, 5: 60}
    run, start = tmp_path / 'p', 50_000
    touch(run, 'front/map/input.json', start)
    touch(run, 'generation/v4-review-0-0.input.json', start + 35 * 60)
    touch(run, 'generation/v4-review-1-0.input.json', start + 35 * 60)
    ledger(run, 'parallel', 5, start + 35 * 60)
    step = phases.progress(run, start, start + 40 * 60, typical)
    assert (step.label, step.index, step.total) == ('검토·수정 (묶음 5개 동시)', 4, 7)
    assert step.remaining == 600 + 240 + 180 + 60


def test_no_sample_means_no_number_and_resumed_files_are_ignored(tmp_path):
    run = tmp_path / 'r'
    touch(run, 'front/map/input.json', 1_000)          # an earlier attempt
    touch(run, 'generation/normalize.json', 90_000)
    result = phases.progress(run, 89_000, 90_600, {0: 60})
    assert result.phase == 1 and result.remaining is None
    assert phases.fraction(100, None, False) is None
