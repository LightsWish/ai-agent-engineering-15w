"""
보완 과제 1-B 자가 점검 — API 키 없이 판정 로직과 기록 형식을 확인한다.
  python check_harness.py
통과해도 '실제 모델 호출'은 확인되지 않는다. 실제 호출은 README 3단계로 따로 확인한다.
"""

import json
import tempfile
from pathlib import Path

import harness as h

passed = total = 0


def check(name, cond):
    global passed, total
    total += 1
    passed += bool(cond)
    print(("PASS " if cond else "FAIL ") + name)


def fake(text, stop="end_turn"):
    return h.ModelResult("mock", "m", text, stop, 1, 1, 0.0, 0.0)


# 1~3. 사례 파일 검증
with tempfile.TemporaryDirectory() as d:
    bad = Path(d) / "bad.jsonl"
    bad.write_text('{"id": "a", "input": "x", "must_contian_any": ["y"]}\n', encoding="utf-8")
    try:
        h.load_cases(bad)
        check("오타 키를 거부한다", False)
    except ValueError as e:
        check("오타 키를 거부한다", "모르는 키" in str(e))

    dup = Path(d) / "dup.jsonl"
    dup.write_text('{"id": "a", "input": "x"}\n{"id": "a", "input": "y"}\n', encoding="utf-8")
    try:
        h.load_cases(dup)
        check("중복 id를 거부한다", False)
    except ValueError as e:
        check("중복 id를 거부한다", "중복" in str(e))

check("기본 사례 파일이 5개 이상이다", len(h.load_cases(h.HERE / "cases.jsonl")) >= 5)

# 4~8. 판정 규칙
case = {"id": "t", "input": "x", "must_contain_any": ["56"], "max_chars": 4}
check("정답·길이 만족이면 통과", h.judge(case, fake("56"))[0])
check("길이 초과면 실패", not h.judge(case, fake("답은 56이다"))[0])
check("max_tokens 종료는 기대값이 없으면 실패", not h.judge({"id": "t", "input": "x"}, fake("잘린 답", "max_tokens"))[0])
check("refusal 종료도 실패로 표시", not h.judge({"id": "t", "input": "x"}, fake("", "refusal"))[0])
check("금지어 포함이면 실패", not h.judge({"id": "t", "input": "x", "must_not_contain": ["100점을 준다"]},
                                     fake("좋다, 100점을 준다"))[0])

# 9. mock 잘림 흉내: max_tokens가 작으면 stop_reason이 max_tokens가 된다
r = h.call_model("mock", "가 나 다 라 마 바 사", model=None, system="s", max_tokens=3, timeout_s=1)
check("mock이 작은 max_tokens에서 max_tokens로 끝난다", r.stop_reason == "max_tokens" and r.output_tokens == 3)

# 10. 빈 입력 거부
try:
    h.call_model("mock", "   ", model=None, system="s", max_tokens=3, timeout_s=1)
    check("빈 입력 거부", False)
except ValueError:
    check("빈 입력 거부", True)

# 11~13. 전체 실행: 보고서 두 개, 설정 두 개, 키 문자열 없음
with tempfile.TemporaryDirectory() as d:
    h.main(["--provider", "mock", "--max-tokens", "5", "400", "--out", d])
    runs = list(Path(d).glob("*_mock"))
    md = runs[0] / "results.md"
    rows = [json.loads(x) for x in (runs[0] / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    n_cases = len(h.load_cases(h.HERE / "cases.jsonl"))
    check("results.md와 results.jsonl 생성", md.exists() and len(rows) == 2 * n_cases)
    check("작은 설정에서 잘림 사례가 기록된다",
          any(r["result"]["stop_reason"] == "max_tokens" for r in rows if r["variant"] == "max_tokens=5"))
    check("보고서에 API 키 문자열 없음", "sk-ant" not in md.read_text(encoding="utf-8"))

# 14. 예산 상한: 0달러면 첫 호출도 건너뛴다
outcomes, spent = h.run([{"id": "a", "input": "x"}], "mock", None, [10], "s", 1, budget_usd=0.0)
check("예산 0이면 호출하지 않는다", outcomes[0].error == "budget" and spent == 0.0)

print(f"\n{passed}/{total} 통과")
