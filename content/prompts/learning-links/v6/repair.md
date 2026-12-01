questions.json의 문항 일부가 형식 검사에 걸렸다. errors.json에 문항마다 걸린 이유가 있다.
걸린 문항만 형식에 맞게 고쳐 $filename 에 {"questions": [...]}로 쓴다. id는 그대로 둔다. 묻는 것과 답의 뜻은 바꾸지 않는다.
형식 설명은 author-task.md에 있다. 마지막 응답은 {"path": "$filename", "sha256": "그 파일의 소문자 SHA256"}만.
