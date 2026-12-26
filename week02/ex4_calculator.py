"""week02 — 도구 호출 왕복: 모델은 '요청서'를 쓰고, 실행은 프로그램이 한다.

ChatGPT 2주차 초안(OpenAI Responses API)과 같은 흐름을 로컬 Ollama 모델로 돌리는 판이다.
API 키·비용이 없다. 표준 라이브러리만 쓴다.

실행 예 (Windows PowerShell / macOS 터미널 공통):
    python week02_tool_call_ollama.py
    python week02_tool_call_ollama.py --request "오늘 날씨 어때?"          # 도구가 필요 없는 요청
    python week02_tool_call_ollama.py --inject unknown_tool               # 검사 단계가 막는지 관찰
    python week02_tool_call_ollama.py --inject missing_arg
    python week02_tool_call_ollama.py --think                             # 생각 켜고 비교

흐름 (한 바퀴):
    1) 사용자 요청 + 도구 목록을 모델에 보낸다
    2) 모델이 tool_calls(요청서)를 돌려주면  -> 3)   /  돌려주지 않으면 그것이 최종 답
    3) 프로그램이 요청서를 '검사'한다 (허용된 도구인가, 인자가 맞는가)
    4) 통과하면 실제 파이썬 함수를 실행한다
    5) 실행 결과를 role=tool 메시지로 기록에 붙이고 1)로 돌아간다
"""

from __future__ import annotations
import ast
import operator
import argparse
import json
import os
import time
import urllib.error
import urllib.request


# ---------------------------------------------------------------------------
# 1. 도구: 진짜 일을 하는 것은 이 평범한 파이썬 함수이다. 모델은 이 코드를 보지 못한다.
# ---------------------------------------------------------------------------
def count_characters(text: str) -> dict:
    return {
        "characters_with_spaces": len(text),
        "characters_without_whitespace": sum(1 for ch in text if not ch.isspace()),
    }


_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def calculate(expression: str) -> dict:
    """사칙연산 식만 계산한다. eval()을 쓰지 않고, 식을 나무 구조로 쪼개 허용된 조각만 계산한다."""
    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        raise ToolRejected(f"허용되지 않은 식 요소: {type(node).__name__}")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as e:
        raise ToolRejected(f"식이 올바르지 않음: {e.msg}") from e
    try:
        return {"expression": expression, "result": ev(tree)}
    except ZeroDivisionError as e:
        raise ToolRejected("0으로 나눌 수 없음") from e
# ---------------------------------------------------------------------------
# 2. 도구 설명서: 모델이 보는 것은 함수가 아니라 이 설명서(이름·설명·인자 형식)뿐이다.
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "count_characters",
            "description": "주어진 글의 글자 수를 공백 포함과 공백 제외로 센다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "글자 수를 셀 글"}
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "사칙연산(+, -, *, /) 식을 계산해 결과를 돌려준다. 예: 1200/3*5",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "숫자와 + - * / 괄호로만 된 식. 음수는 된다(예: -3+5). 단위(원, 개)와 거듭제곱(**)은 안 된다",
                    }
                },
                "required": ["expression"],
            },
        },
    },
]
# REGISTRY = {
#    "count_characters": count_characters
# }  # 허용 목록: 여기에 없는 도구는 실행하지 않는다
REQUIRED_ARGS = {"count_characters": {"text"}}
REGISTRY = {"count_characters": count_characters, "calculate": calculate}
REQUIRED_ARGS = {"count_characters": {"text"}, "calculate": {"expression"}}
SYSTEM = (
    "너는 간결한 한국어 조수다. 글자 수를 묻는 요청에는 반드시 count_characters 도구를 써라. "
    "계산이 필요하면 암산하지 말고 calculate 도구를 써라. "
    "도구 결과를 받기 전에는 글자 수를 말하지 마라."
)
DEFAULT_REQUEST = "다음 자막의 글자 수를 공백 포함과 공백 제외로 알려 줘: 오늘도 한 걸음씩, 내 속도로 춤춘다."


class ToolRejected(Exception):
    """검사 단계에서 거부된 요청서."""


# ---------------------------------------------------------------------------
# 3. 검사: 모델의 요청서를 믿지 않고 코드가 다시 확인한다. 실행 권한은 여기에 있다.
# ---------------------------------------------------------------------------
def validate(name: str, args) -> dict:
    if name not in REGISTRY:
        raise ToolRejected(f"허용되지 않은 도구: {name!r}")
    if isinstance(args, str):  # 일부 판은 인자를 JSON 문자열로 준다
        try:
            args = json.loads(args)
        except json.JSONDecodeError as e:
            raise ToolRejected(f"인자가 올바른 JSON이 아님: {e}") from e
    if not isinstance(args, dict):
        raise ToolRejected(f"인자는 객체여야 함: {type(args).__name__}")
    if set(args) != REQUIRED_ARGS[name]:
        raise ToolRejected(
            f"인자 이름 불일치: 받은 {sorted(args)}, 필요한 {sorted(REQUIRED_ARGS[name])}"
        )
    if not all(isinstance(v, str) for v in args.values()):
        raise ToolRejected("인자 값은 모두 문자열이어야 함")
    return args


def inject_fault(name: str, args, mode: str | None):
    """실습용 결함 주입: 모델이 잘못된 요청서를 썼다고 가정하고 검사 단계를 관찰한다."""
    if mode == "unknown_tool":
        return "delete_all_files", args
    if mode == "missing_arg":
        return name, {}
    return name, args


# ---------------------------------------------------------------------------
# 4. 모델 호출: agent_v0의 call_model과 같은 자리. 기록(messages) 전체를 매번 다시 보낸다.
# ---------------------------------------------------------------------------
def call_ollama(messages, model, think, num_ctx, num_predict, timeout):
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    payload = {
        "model": model,
        "messages": messages,
        "tools": TOOLS,
        "stream": False,
        "think": think,
        "options": {"num_ctx": num_ctx, "num_predict": num_predict},
    }
    req = urllib.request.Request(
        f"{host}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    data["_latency_s"] = round(time.perf_counter() - t0, 2)
    return data


# ---------------------------------------------------------------------------
# 5. 반복: 이 while 문이 '에이전트'의 뼈대이다. 다음 행동은 모델이 정하고, 종료 조건은 코드가 건다.
# ---------------------------------------------------------------------------
def run(request, model, think, num_ctx, num_predict, timeout, max_turns, inject):
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": request},
    ]
    for turn in range(1, max_turns + 1):
        data = call_ollama(messages, model, think, num_ctx, num_predict, timeout)
        msg = data.get("message", {})
        calls = msg.get("tool_calls") or []
        print(
            f"\n[{turn}회차] 모델 응답  done_reason={data.get('done_reason')}  "
            f"in={data.get('prompt_eval_count')} out={data.get('eval_count')}  {data['_latency_s']}s"
        )
        if msg.get("thinking"):
            print(f"  생각(앞 80자): {msg['thinking'][:80]!r}")

        if not calls:  # 요청서가 없으면 = 최종 답
            print("  도구 요청 없음 -> 최종 답으로 처리")
            if data.get("done_reason") == "length":
                print("  [경고] 상한에 걸려 잘린 답이다. 그대로 쓰면 안 된다.")
            return msg.get("content", "")

        # 모델의 요청서를 기록에 그대로 남긴다 (다음 회차에 모델이 자기 요청을 보도록)
        messages.append(
            {
                "role": "assistant",
                "content": msg.get("content", ""),
                "thinking": msg.get("thinking", ""),
                "tool_calls": calls,
            }
        )
        for call in calls:
            fn = call.get("function", {})
            name, args = inject_fault(fn.get("name"), fn.get("arguments"), inject)
            print(f"  요청서: 도구={name!r} 인자={args!r}")
            try:
                checked = validate(name, args)
                result = REGISTRY[name](**checked)
                print(f"  검사 통과 -> 실행 결과: {result}")
                content = json.dumps(result, ensure_ascii=False)
            except ToolRejected as e:
                print(f"  검사 거부 -> 실행하지 않음: {e}")
                content = json.dumps({"error": str(e)}, ensure_ascii=False)
            messages.append(
                {"role": "tool", "tool_name": fn.get("name"), "content": content}
            )
        inject = None  # 결함은 첫 회차에만 주입한다
    raise RuntimeError(f"{max_turns}회 안에 끝나지 않았다 (종료 조건 작동)")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--request", default=DEFAULT_REQUEST)
    p.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", "qwen3.5:4b"))
    p.add_argument("--think", action="store_true", help="생각 과정을 켠다 (기본: 끔)")
    p.add_argument(
        "--num-ctx", type=int, default=4096, help="문맥 크기. bad_alloc이 나면 2048"
    )
    p.add_argument("--num-predict", type=int, default=1500)
    p.add_argument("--timeout", type=float, default=180)
    p.add_argument("--max-turns", type=int, default=3)
    p.add_argument("--inject", choices=["unknown_tool", "missing_arg"], default=None)
    a = p.parse_args()
    try:
        answer = run(
            a.request,
            a.model,
            a.think,
            a.num_ctx,
            a.num_predict,
            a.timeout,
            a.max_turns,
            a.inject,
        )
    except urllib.error.URLError as e:
        raise SystemExit(
            f"Ollama 연결 실패: {e}  (Ollama가 켜져 있는지, HTTP 500이면 --num-ctx 2048)"
        )
    print("\n=== 최종 답 ===\n" + answer)
    expected = count_characters(DEFAULT_REQUEST.split(": ", 1)[1])
    if a.request == DEFAULT_REQUEST:
        print(f"\n[대조] 파이썬이 직접 센 값: {expected}")


if __name__ == "__main__":
    main()
