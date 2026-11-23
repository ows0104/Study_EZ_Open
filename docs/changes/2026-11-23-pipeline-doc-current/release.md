# pipeline.md·README 흐름을 현행 Main Quiz로 — 배포 준비

## 코드 리뷰·검증 결과
- **docs-links**: 통과. `docs/pipeline.md`·`README.md`의 상대 링크를 node로 모두 해석했고, 없는 파일이 없다.
- **mermaid-render**: 통과. 바꾼 도식 4개(1·3·4·5절)를 mermaid 11.4.1의 `parse`·`render`로 그렸고 오류가 없다.
  - 2절(Pre)은 바꾸지 않았다.
- 코드 변경이 없어 단위 검사는 해당하지 않는다.
- master에 병합하면 자동 배포가 돌지만, 문서만 바뀌므로 API·웹 동작은 그대로다.
