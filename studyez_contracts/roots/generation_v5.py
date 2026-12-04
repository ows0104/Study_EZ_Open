"""root-generation/5 (docs/changes/2026-11-30-main-quiz-v5): the first bank is trusted.

The run keeps each /4 judgment once — coverage, map check, item review, clinical context, medical review — and has
no add round, no fix round, no supplement and no re-judgment. A question of the first bank leaves only by an intake
format error, a true duplicate or an operator's exclusion; a review remark is recorded and decides nothing.

Nothing of the published document is new: the assembly is /4's (`generation_v4.assemble`, placement `serve`), the
document says `root-generation/4` (the server's per-task state, carry-over and document validation key on that
value) and the manifest carries the /4 keys with `addRounds: 0` and `fixes: []`. The policy name `root-generation/5`
is in the packet and the manifest only; requests name it by the pipeline `map-tree/4`.

This module adds the index of the exam questions the bank authoring is given (spec R0). The stage that matches each
of them to the questions that ask it, and the fills, are later steps of the same change."""
import re
from . import generation_v3 as v3
from . import generation_v4 as v4
from studyez_contracts.learning_links.validate import require

POLICY = 'root-generation/5'
PREFIX = 'v5-'
PROMPTS = ('v3', 'v4', 'v5')        # looked up newest first (runner.root_native_json.task_for)

# The checks of a /4 result with the /5 name and stage prefix: every /4 proof holds for a run with no add and no fix.
FLAVOR = {**v4.FLAVOR, 'policy': POLICY, 'prefix': PREFIX}


def validate_result(value, packet):
    return v3.check_result(value, packet, FLAVOR)


# ---------------------------------------------------------------- exam index (R0)
EXAM_INDEX = 'exam-index/1'
EXAM_ITEM = re.compile(r'^\s*((?:19|20)\d{2}(?:-[12])?)\s*\|\s*([^|\n]*?)\s*\|\s*(R?\d{1,3})\s*번', re.M)   # as v4.EXAM_HEADER, with groups


def exam_index(source_id, text):
    """The exam questions of one exam source, read from the heads of its material text (the common jokbo PDF,
    docs/policies/jokbo-attachments.md): `연도 | 교수 | N번` and `참고 기출` on a page of another professor's question.
    No model reads it. A question that continues on the next page carries the same head, so its pages are joined.
    A text with no headed page is not in that format: the index is empty and says so."""
    marks = list(v4.EXAM_PAGE.finditer(text))
    items, order = {}, []
    for i, m in enumerate(marks):
        head = text[m.end():(marks[i + 1].start() if i + 1 < len(marks) else len(text))][:v4.EXAM_HEAD_CHARS]
        found = EXAM_ITEM.search(head)
        if not found:
            continue
        year, professor, number = found.group(1), found.group(2).strip(), found.group(3)
        key = (year, professor, number)
        if key not in items:
            items[key] = {'item_id': f'{source_id}:{year}-{professor}-{number}', 'source_id': source_id, 'year': year,
                          'professor': professor, 'number': number, 'pages': [], 'own': True}
            order.append(key)
        items[key]['pages'].append(int(m.group(1)))
        if v4.REFERENCE_MARK in head:
            items[key]['own'] = False
    return {'schema_version': EXAM_INDEX, 'source_id': source_id, 'pages': len(marks), 'headed': bool(items),
            'items': [items[k] for k in order]}


def check_exam_index(value):
    require(type(value) is dict and set(value) == {'schema_version', 'sources'} and value['schema_version'] == EXAM_INDEX
            and type(value['sources']) is list, 'exam index: malformed')
    for s in value['sources']:
        require(type(s) is dict and set(s) == {'schema_version', 'source_id', 'pages', 'headed', 'items'}
                and s['headed'] == bool(s['items']) and type(s['pages']) is int, 'exam index: malformed source')
        for item in s['items']:
            require(set(item) == {'item_id', 'source_id', 'year', 'professor', 'number', 'pages', 'own'}
                    and item['source_id'] == s['source_id'] and item['pages'] == sorted(set(item['pages']))
                    and all(type(p) is int and 1 <= p <= s['pages'] for p in item['pages']) and type(item['own']) is bool,
                    'exam index: malformed item')
        require(len({i['item_id'] for i in s['items']}) == len(s['items']), 'exam index: duplicate item')
    return value


def exam_index_of(texts):
    """{exam source id: its material text} → the index file the bank authoring reads (`exam-items.json`)."""
    return check_exam_index({'schema_version': EXAM_INDEX, 'sources': [exam_index(sid, text) for sid, text in texts.items()]})
