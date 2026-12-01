# 1. 미션

「$title」의 복습 문항(questions.json)이 이미 있다.
올해 필기(S1)와 족보(S2)를 다시 보고, 꼭 물어야 하는데 빠진 것을 찾아 그 문항만 더 쓴다.
있는 문항은 고치지 않는다. 빠진 것이 없으면 쓰지 않는다.

확인할 것은 세 가지다.

1. **족보 문항마다.** 올해 담당 교수의 문항(exam-items.json의 own=true)을 하나씩 본다.
   정답이 말한 연결을 답 자리에서 묻는 문항이 있는가. 오답 선지가 꺾은 연결을 가려내게 하는 문항이 있는가.
2. **교수의 말마다.** 필기에 적힌 교수의 예고와 강조(시험에 낸다, 알아 두라, 기억하라, 중요하다)를 하나씩 본다.
   그 내용을 답 자리에서 묻는 문항이 있는가.
3. **발문이 그냥 준 연결마다.** 있는 문항의 발문이 전제로 깔아 준 연결 가운데 이 강의에서 배우는 것을 본다.
   그 연결을 답 자리에서 묻는 문항이 있는가.

$philosophy

$format

$rules
- 오답 선지가 꺾은 연결은 족보 문항 하나에 문항 하나로 묶어 묻는다(mcq나 ox).
- 족보 문항이 이 강의가 가르치지 않은 것을 물었으면 문항을 쓰지 않고 outside에 이유를 적는다.

# 5. 계약

입력: input.json, material/*.md, material/*.png, exam-items.json, questions.json
출력: $filename 에 아래 모양으로 쓴다. 마지막 응답은 {"path": "$filename", "sha256": "그 파일의 소문자 SHA256"}만.

{"exam": [{"item_id": "S2:2025-강은하-1", "link": "정답이 말한 연결", "asked_by": ["Q012"], "twists_by": ["Q051"], "outside": ""}],
 "remarks": [{"quote": "교수의 말 원문", "page": 12, "asked_by": ["Q020"]}],
 "roots": [{"link": "발문이 그냥 준 연결", "given_by": ["Q030"], "asked_by": ["Q052"]}],
 "questions": []}

- exam: 올해 담당 교수의 족보 문항 전부. asked_by는 정답의 연결을 답 자리에서 묻는 문항, twists_by는 꺾인 연결을 가려내게 하는 문항이다.
- remarks: 필기에 적힌 교수의 예고와 강조 전부.
- roots: 답 자리에서 묻는 문항이 없던 것만 적는다.
- asked_by와 twists_by에는 있는 문항의 id나 새로 쓴 문항의 id를 적는다.
- questions: 새로 쓴 문항만. 모양은 questions.json의 문항과 같고 id는 $next 부터 잇는다.
$fields
