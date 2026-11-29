# materials/ — Claude가 만든 수업 자료 (학습 증거 아님)

이 폴더의 파일은 Claude가 올린 수업 자료·실습 코드·그림 생성 코드이다. 학습 증거로 세지 않는다.
학습자 본인의 코드·실행 결과·기록은 저장소 루트의 week01/, week02/ … 폴더에 학습자가 직접 커밋한다.

| 폴더 | 내용 | 관련 문서(구글드라이브 '에이전트' 폴더) |
|---|---|---|
| week01b/ | 보완 과제 1-B 하네스 원본(harness.py, check_harness.py, cases.jsonl 기본 6문항 등) | Claude_보완1-B_ai-agent-engineering-15w |
| ch1_tokens/ | 1장 2절 토큰 실험: tok_view.py(토큰 조각 보기), measure_tokens.ps1(입력 토큰 측정), figure_scripts/(그림 재생성) | Claude_원고초안_1장2절_모델은무엇을읽는가 |
| week02/ | 2주차 도구 호출: week02_tool_call_ollama.py, EXPERIMENT_LOG.md 양식, fake_ollama_for_test.py(키 없이 왕복 시험용 가짜 서버), figure_scripts/ | Claude_2주차_교안_수정안 |

그림 재생성: 저장소 루트에서 `python materials/ch1_tokens/figure_scripts/fig_token_tiles_v2.py` (matplotlib, Noto Sans CJK KR 글꼴 필요). 결과는 figures/에 저장된다.
