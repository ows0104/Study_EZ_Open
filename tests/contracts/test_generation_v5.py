"""root-generation/5 contracts (docs/changes/2026-11-30-main-quiz-v5): the exam index and the map-tree/4 names."""
import pytest

from studyez_contracts.roots import generation_v5 as v5
from studyez_contracts.roots import map_tree

EXAM_TEXT = """## S2 physical PDF page 1
감염과 면역 | 류마티스 관절염
2025 | 이은봉 | 28번
같은 교수 기출 우선 | 원본 p.127
RF에 대해 옳은 것은?

## S2 physical PDF page 2
감염과 면역 | 류마티스 관절염
2025 | 이은봉 | 28번
같은 교수 기출 우선 | 원본 p.127 | 계속

## S2 physical PDF page 3
감염과 면역 | 류마티스 관절염
2020 | 송영욱 | 10번
참고 기출 | 원본 p.132

## S2 physical PDF page 4
감염과 면역 | 류마티스 관절염
원본 정답표
"""


def test_the_exam_index_lists_each_question_once_with_its_pages_and_whose_it_is():
    index = v5.exam_index('S2', EXAM_TEXT)
    assert index['headed'] is True and index['pages'] == 4
    assert [(i['item_id'], i['pages'], i['own']) for i in index['items']] == [
        ('S2:2025-이은봉-28', [1, 2], True),          # a question that continues on the next page is one item
        ('S2:2020-송영욱-10', [3], False)]            # 참고 기출: another professor's; the answer sheet is no item
    assert v5.exam_index_of({'S2': EXAM_TEXT})['sources'] == [index]


def test_a_text_that_is_not_in_the_common_format_gives_an_empty_index_that_says_so():
    index = v5.exam_index('S2', '## S2 physical PDF page 1\n1. 옳은 것은?\n\n## S2 physical PDF page 2\n2. 틀린 것은?\n')
    assert index == {'schema_version': v5.EXAM_INDEX, 'source_id': 'S2', 'pages': 2, 'headed': False, 'items': []}
    assert v5.exam_index_of({}) == {'schema_version': v5.EXAM_INDEX, 'sources': []}


def test_a_malformed_index_is_refused():
    index = v5.exam_index_of({'S2': EXAM_TEXT})
    index['sources'][0]['items'][0]['pages'] = [9]
    with pytest.raises(ValueError):
        v5.check_exam_index(index)


def test_map_tree_4_is_the_map_tree_3_front_with_the_new_policy_name():
    assert map_tree.format_for('map-tree/4') == 'source-assessment/2-map-tree/4'
    assert map_tree.PIPELINE4 in map_tree.WITH_BANK and map_tree.PIPELINE4 in map_tree.CHECKLIST
    assert map_tree.GENERATION_POLICY4 == v5.POLICY == 'root-generation/5'
    assert v5.FLAVOR['prefix'] == 'v5-' and v5.FLAVOR['policy'] == v5.POLICY
