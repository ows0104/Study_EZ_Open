"""답에 붙는 검수 메모(reviewNotes·reviewIssues)를 출제 기록에서 판마다 한 번만 뽑아 둔다(2026-11-12).

출제 기록 `root_generation.result`는 판당 3.6–9.5 MB(운영 측정)인데, 답 하나에 붙는 것은 「ok가 아닌」 검수 메모와
그 문항을 부르는 이슈뿐이다. 다음 문제 미리 받기(prepare)·답 보기 화면·개인 수정 저장이 이 result를 요청마다 통째로
읽어 prepare가 1.2–4.4 s 걸렸다. 그래서 출제 기록은 result 없이 읽고(routes.root_learning.active_generation),
메모만 (기록 ID, result_digest)마다 한 번 뽑아 인스턴스 메모리에 둔다. result는 넣기만 하고 고치지 않으며
digest가 바뀌면 키가 바뀐다. 뽑은 결과는 예전 revealed_answer가 만들던 값과 같다.
"""
from __future__ import annotations

import threading
from collections import OrderedDict

from sqlalchemy import select

LIMIT = 64
_lock = threading.Lock()
_load_lock = threading.Lock()
_cache: OrderedDict[tuple[str, str], dict] = OrderedDict()

SERVE = 'review-relations/3'   # studyez_contracts.roots.generation_v4.REVIEW_PLACEMENT3
REPLACEMENT_POLICIES = ('verified-main-quiz-replacement/1', 'verified-main-quiz-curation/1')


def extract(result: dict) -> dict:
    """{'notes': 문항 ID가 붙은 ok 아닌 메모 전부, 'issues': 기록 전체 이슈}. 문항별 거르기는 부르는 쪽."""
    if result.get('policy') in REPLACEMENT_POLICIES:
        from app.root_learning.replacement_import import report
        summary = report(result)
        return {'notes': summary['questionNotes'], 'issues': summary['issues']}
    meta = result.get('manifest') or {}
    medical = '의학 검토' if meta.get('medicalFinal') else '독립 정답 검수'
    if (meta.get('placement') or {}).get('policy') == SERVE:
        # 흠 표시 후 서비스(docs/changes/2026-11-29-points-never-dropped): 문항 검토가 정답에 남긴 지적만 학생에게
        # 「검토 의견」으로 보인다(opinion). 모양(설계) 지적은 관리자 보고에만 있다. 원본 대조 판정에는 모양 지적이
        # 섞여 있으므로(recall_units) 문항 검토 기록에서 정답 판정만 읽는다.
        notes = [{'source': '원본 대조', 'question_id': r['question_id'], 'verdict': r['verdict'], 'note': r['note'],
                  'suggested_answer': r['suggested_answer'], 'opinion': True}
                 for r in meta['itemReviews'] if r['verdict'] != 'ok']
        notes += [{'source': medical, **r} for r in result['medical']['reviews'] if r['verdict'] != 'ok']
        issues = result['sourceAudit']['input_issues'] + result['validation']['errors'] + result['validation']['warnings']
        return {'notes': notes, 'issues': issues}
    notes = [{'source': label, **r}
             for label, checks in [('원본 대조', result['sourceAudit']['question_checks']), (medical, result['medical'])]
             for r in checks['reviews'] if r['verdict'] != 'ok']
    issues = result['sourceAudit']['input_issues'] + result['validation']['errors'] + result['validation']['warnings']
    return {'notes': notes, 'issues': issues}


def marked_pages(result: dict) -> list[int]:
    """족집게형 강의에서 교수가 짚은 S1 쪽(v6 결과의 manifest.v6.marked). 답 화면이 그 쪽 슬라이드에 「교수가 짚은 쪽」을 붙인다
    (marked-links/1, docs/changes/2026-12-22-marked-page-links). 없으면 []."""
    v6 = ((result.get('manifest') or {}).get('v6') or {}) if type(result) is dict else {}
    if not v6.get('marked'):
        return []
    from studyez_contracts.roots.generation_v6 import marked_pages as pages
    return pages(v6['marked'])


def for_generation(db, generation) -> dict:
    """이 출제 기록의 메모 묶음. 처음 한 번만 result를 읽는다(인스턴스 전체에서 한 번에 하나)."""
    key = (generation.id, generation.result_digest or '')
    hit = _get(key)
    if hit is not None:
        return hit
    from app.models.root_generation import RootGeneration
    with _load_lock:
        hit = _get(key)
        if hit is not None:
            return hit
        result = db.scalar(select(RootGeneration.result).where(RootGeneration.id == generation.id))
        value = extract(result) if result else {'notes': [], 'issues': []}
        value['markedPages'] = marked_pages(result) if result else []
        del result
        _put(key, value)
        return value


def _get(key):
    with _lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
        return hit


def _put(key, value):
    with _lock:
        _cache[key] = value
        _cache.move_to_end(key)
        while len(_cache) > LIMIT:
            _cache.popitem(last=False)


def clear():
    with _lock:
        _cache.clear()
