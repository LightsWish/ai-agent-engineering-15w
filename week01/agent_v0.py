"""
1주차: 모델 연결과 에이전트 구조 — 최소 실행 프로그램 (agent_v0)

구조
    1) 입력 받기(perceive)      : 명령줄 인수 또는 대화형 입력
    2) 모델에 판단 맡기기(decide): call_model() 한 함수만 제공자를 안다
    3) 결과 내보내기(act)        : 화면 출력 + 실행 로그(JSONL) 기록

제공자(provider)
    anthropic : 실제 Claude API 호출 (종량 과금, ANTHROPIC_API_KEY 필요)
    ollama    : 내 PC의 로컬 모델 호출 (무료, Ollama 설치 필요)
    mock      : API 없이 구조만 확인하는 모의 응답 (실제 에이전트 실행이 아님)

실행 예
    python agent_v0.py --provider mock --prompt "에이전트를 한 문장으로 정의하라"
    python agent_v0.py --provider anthropic --prompt "에이전트를 한 문장으로 정의하라"
    python agent_v0.py --provider anthropic --chat
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent

# 제공자별 기본 모델. 모델 이름은 바뀌므로 공식 문서에서 확인한 뒤 고친다.
# (2026-11-16 platform.claude.com/docs/en/models/overview 확인)
DEFAULT_MODELS = {
    "anthropic": "claude-haiku-5-5",
    "ollama": "gemma4",
    "mock": "mock-echo",
}

# 비용 추정용 단가(USD / 100만 토큰). 2026-11-16 가격 페이지 확인값.
# 프롬프트 10만 토큰 이하 기준이며, 청구 금액의 근거는 콘솔의 실제 사용량이다.
PRICES_PER_MTOK = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}

DEFAULT_SYSTEM = (
    "너는 간결한 한국어 조수다. 답은 3문장 이내로 쓰고, 모르는 것은 모른다고 말한다."
)


@dataclass
class ModelResult:
    """제공자가 달라도 같은 모양으로 돌려주는 결과. 나머지 코드는 이것만 본다."""

    provider: str
    model: str
    text: str
    stop_reason: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    est_cost_usd: float | None


# ---------------------------------------------------------------------------
# 환경 설정
# ---------------------------------------------------------------------------
def load_dotenv(path: Path) -> None:
    """KEY=VALUE 형식의 .env 파일을 읽어 환경변수에 넣는다.
    이미 설정된 환경변수는 덮어쓰지 않는다. (외부 패키지 없이 쓰려고 직접 구현)"""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    if model not in PRICES_PER_MTOK:
        return None
    pin, pout = PRICES_PER_MTOK[model]
    return round(input_tokens / 1e6 * pin + output_tokens / 1e6 * pout, 8)


# ---------------------------------------------------------------------------
# 제공자별 호출부: 이 아래 세 함수만 제공자의 세부 사항을 안다
# ---------------------------------------------------------------------------
def _call_anthropic(model, system, messages, max_tokens, timeout_s) -> ModelResult:
    try:
        import anthropic
    except ImportError:
        raise SystemExit("anthropic 패키지가 없다. pip install -r requirements.txt 를 먼저 실행한다.")

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit(
            "ANTHROPIC_API_KEY가 설정되지 않았다. .env.example을 .env로 복사해 키를 넣거나 "
            "환경변수로 설정한다. 키를 코드에 직접 쓰지 않는다."
        )

    client = anthropic.Anthropic(timeout=timeout_s, max_retries=2)
    t0 = time.perf_counter()
    try:
        resp = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
        )
    except anthropic.AuthenticationError:
        raise SystemExit("인증 실패(401): API 키가 틀렸거나 비활성 상태다.")
    except anthropic.NotFoundError:
        raise SystemExit(f"모델을 찾지 못했다(404): '{model}'. 공식 문서의 모델 이름을 확인한다.")
    except anthropic.RateLimitError:
        raise SystemExit("요청 한도 초과(429): 잠시 뒤 다시 실행하거나 크레딧 잔액을 확인한다.")
    except anthropic.APITimeoutError:
        raise SystemExit(f"시간 초과: {timeout_s}초 안에 응답이 오지 않았다.")
    except anthropic.APIConnectionError:
        raise SystemExit("API 서버에 연결하지 못했다. 네트워크를 확인한다.")
    except anthropic.APIStatusError as e:
        raise SystemExit(f"API 오류({e.status_code}): {e.message}")
    latency = time.perf_counter() - t0

    text = "".join(b.text for b in resp.content if b.type == "text")
    return ModelResult(
        provider="anthropic",
        model=resp.model,
        text=text,
        stop_reason=str(resp.stop_reason),
        input_tokens=resp.usage.input_tokens,
        output_tokens=resp.usage.output_tokens,
        latency_s=round(latency, 3),
        est_cost_usd=estimate_cost(model, resp.usage.input_tokens, resp.usage.output_tokens),
    )


def _call_ollama(model, system, messages, max_tokens, timeout_s) -> ModelResult:
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system}] + messages,
        "stream": False,
        "options": {"num_predict": max_tokens},
    }
    req = urllib.request.Request(
        f"{host}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise SystemExit(f"Ollama({host})에 연결하지 못했다: {e}. 'ollama serve' 실행 여부를 확인한다.")
    latency = time.perf_counter() - t0
    return ModelResult(
        provider="ollama",
        model=model,
        text=data.get("message", {}).get("content", ""),
        stop_reason=str(data.get("done_reason", "unknown")),
        input_tokens=int(data.get("prompt_eval_count", 0)),
        output_tokens=int(data.get("eval_count", 0)),
        latency_s=round(latency, 3),
        est_cost_usd=0.0,
    )


def _call_mock(model, system, messages, max_tokens, timeout_s) -> ModelResult:
    """모델 없이 구조를 확인하는 모의 응답. 판단을 하지 않으므로 에이전트 실행으로 치지 않는다."""
    t0 = time.perf_counter()
    last = messages[-1]["content"]
    text = f"[MOCK] 입력 {len(last)}자를 받았다. 대화 누적 메시지 {len(messages)}개. (실제 모델 응답 아님)"
    in_tok = len((system + " ".join(m["content"] for m in messages)).split())
    return ModelResult(
        provider="mock",
        model=model,
        text=text,
        stop_reason="end_turn",
        input_tokens=in_tok,
        output_tokens=len(text.split()),
        latency_s=round(time.perf_counter() - t0, 3),
        est_cost_usd=0.0,
    )


PROVIDERS = {"anthropic": _call_anthropic, "ollama": _call_ollama, "mock": _call_mock}


def call_model(
    provider: str,
    messages: list[dict],
    *,
    model: str | None = None,
    system: str = DEFAULT_SYSTEM,
    max_tokens: int = 300,
    timeout_s: float = 30.0,
) -> ModelResult:
    """에이전트의 나머지 부분이 모델을 부르는 유일한 입구.
    messages는 [{"role": "user"|"assistant", "content": str}, ...] 형식이다."""
    if provider not in PROVIDERS:
        raise ValueError(f"알 수 없는 제공자: {provider}. 가능한 값: {list(PROVIDERS)}")
    if not messages or messages[-1]["role"] != "user":
        raise ValueError("마지막 메시지는 user 역할이어야 한다.")
    return PROVIDERS[provider](model or DEFAULT_MODELS[provider], system, messages, max_tokens, timeout_s)


# ---------------------------------------------------------------------------
# 기록과 출력
# ---------------------------------------------------------------------------
def write_log(log_path: Path, prompt: str, result: ModelResult) -> None:
    """한 번의 호출을 JSONL 한 줄로 남긴다. 키·비밀값은 기록하지 않는다."""
    record = {"ts": datetime.now(timezone.utc).isoformat(), "prompt": prompt, **asdict(result)}
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def show(result: ModelResult) -> None:
    print(result.text)
    cost = "n/a" if result.est_cost_usd is None else f"${result.est_cost_usd:.6f}"
    print(
        f"\n--- {result.provider}/{result.model} | stop={result.stop_reason} | "
        f"in={result.input_tokens} out={result.output_tokens} | "
        f"{result.latency_s}s | 추정비용={cost}",
        file=sys.stderr,
    )


# ---------------------------------------------------------------------------
# 진입점
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    load_dotenv(HERE / ".env")
    load_dotenv(HERE.parent / ".env")

    p = argparse.ArgumentParser(description="1주차 최소 에이전트 실행 프로그램")
    p.add_argument("--provider", default=os.environ.get("AGENT_PROVIDER", "mock"), choices=list(PROVIDERS))
    p.add_argument("--model", default=None, help="생략하면 제공자 기본 모델")
    p.add_argument("--prompt", default=None, help="한 번만 묻고 끝낼 질문")
    p.add_argument("--chat", action="store_true", help="대화형 모드 (빈 줄 또는 /quit 로 종료)")
    p.add_argument("--system", default=DEFAULT_SYSTEM)
    p.add_argument("--max-tokens", type=int, default=300)
    p.add_argument("--timeout", type=float, default=30.0)
    p.add_argument("--log", default=str(HERE / "logs" / "runs.jsonl"))
    args = p.parse_args(argv)
    log_path = Path(args.log)

    if args.provider == "mock":
        print("[안내] mock 제공자는 구조 확인용이며 실제 에이전트 실행이 아니다.", file=sys.stderr)

    if args.prompt is not None:
        messages = [{"role": "user", "content": args.prompt}]
        result = call_model(args.provider, messages, model=args.model, system=args.system,
                            max_tokens=args.max_tokens, timeout_s=args.timeout)
        show(result)
        write_log(log_path, args.prompt, result)
        return 0

    if args.chat:
        messages: list[dict] = []
        total_cost = 0.0
        while True:
            try:
                user = input("\n나> ").strip()
            except EOFError:
                break
            if not user or user == "/quit":
                break
            messages.append({"role": "user", "content": user})
            result = call_model(args.provider, messages, model=args.model, system=args.system,
                                max_tokens=args.max_tokens, timeout_s=args.timeout)
            print("모델> ", end="")
            show(result)
            write_log(log_path, user, result)
            messages.append({"role": "assistant", "content": result.text})
            total_cost += result.est_cost_usd or 0.0
        print(f"\n대화 종료. 누적 메시지 {len(messages)}개, 누적 추정비용 ${total_cost:.6f}", file=sys.stderr)
        return 0

    p.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
