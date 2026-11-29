# 보완 과제 1-B 1차 출처 읽기

## 지정 문서
Claude 공식 문서, "Stop reasons and fallback"
https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons
(보조) 모델 개요(모델 이름·단가): https://platform.claude.com/docs/en/about-claude/models/overview
(두 링크 모두 2026-11-23 접속 확인)

## 요지 3줄 (직접 쓴다)
1.
2.
3.

## 이번 구현과의 연결 (3~5문장)
- 문서가 권하는 `max_tokens` 처리 두 가지 가운데 harness.py가 하는 것과 하지 않는 것:
- 문서는 refusal이 오류가 아니라 정상 응답(HTTP 200)으로 온다고 한다. harness.py에서 이것은 어디서 걸러지는가:
- 2주차 도구 호출에서 새로 다뤄야 할 종료 사유는 무엇이며, 지금 코드는 그것을 어떻게 판정하는가:
