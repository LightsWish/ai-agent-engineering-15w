"""
보완 과제 1-B: 모델 응답 실험대(harness) — 사례 묶음을 여러 설정으로 돌려 응답 계약을 확인한다.

1주차(agent_v0)가 "질문 하나 → 응답 하나"였다면, 이 프로그램은
  1) 사례 파일(cases.jsonl)의 입력을 차례로 모델에 보내고
  2) 응답의 종료 사유(stop_reason)와 토큰·지연·비용을 기록하고
  3) 사례마다 적어 둔 기대 조건(포함어·금지어·길이·종료 사유)으로 통과 여부를 판정하고
  4) 설정(variant)별 결과를 표(results.md)와 원자료(results.jsonl)로 남긴다.

제공자
  anthropic : 실제 Claude API (종량 과금, ANTHROPIC_API_KEY 필요)
  ollama    : 로컬 모델 (무료, Ollama 설치 필요)
  mock      : 결정적 모의 응답 (구조 확인용, 실제 에이전트 실행이 아니다)

실행 예
  python harness.py --provider mock
  python harness.py --provider anthropic --max-tokens 30 400 --budget-usd 0.05
  python harness.py --provider ollama --model gemma4
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent

# 모델 이름·단가는 바뀐다. 2026-11-23 platform.claude.com/docs/en/about-claude/models/overview 확인값.
# Haiku 5.5는 문서에 "From $0.10 / From $0.50"으로 표시되어 있으므로 하한 추정치로만 쓴다.
DEFAULT_MODELS = {"anthropic": "claude-haiku-5-5", "ollama": "gemma4", "mock": "mock-echo"}
PRICES_PER_MTOK = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}

# 응답을 그대로 써도 되는 종료 사유와, 사람이 확인해야 하는 종료 사유
# (공식 문서 "Stop reasons and fallback" 기준)
USABLE_STOPS = {"end_turn", "stop_sequence"}
NEEDS_ATTENTION = {"max_tokens", "refusal", "model_context_window_exceeded", "pause_turn"}


@dataclass
class ModelResult:
    provider: str
    model: str
    text: str
    stop_reason: str
    input_tokens: int
    output_tokens: int
    latency_s: float
    est_cost_usd: float | None


@dataclass
class CaseOutcome:
    case_id: str
    variant: str
    passed: bool
    reasons: list[str] = field(default_factory=list)
    result: ModelResult | None = None
    error: str | None = None


class ProviderError(RuntimeError):
    """제공자 호출 실패. 실험대는 이 오류를 사례 하나의 실패로 기록하고 다음 사례로 넘어간다."""


# ---------------------------------------------------------------------------
# 환경 설정
# ---------------------------------------------------------------------------
def load_dotenv(path: Path) -> None:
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
# 제공자 호출부: 아래 세 함수만 제공자의 세부 사항을 안다
# ---------------------------------------------------------------------------
def _call_anthropic(model, system, user_text, max_tokens, timeout_s) -> ModelResult:
    try:
        import anthropic
    except ImportError as e:
        raise ProviderError("anthropic 패키지가 없다. pip install -r requirements.txt") from e
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise ProviderError("ANTHROPIC_API_KEY가 없다. .env.example을 .env로 복사해 키를 넣는다.")

    client = anthropic.Anthropic(timeout=timeout_s, max_retries=2)
    t0 = time.perf_counter()
    try:
        resp = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user_text}],
        )
    except anthropic.APIStatusError as e:  # 401, 404, 429, 5xx 등
        raise ProviderError(f"API 오류({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:  # 시간 초과 포함
        raise ProviderError(f"연결 실패 또는 시간 초과: {e}") from e
    latency = time.perf_counter() - t0
    text = "".join(b.text for b in resp.content if b.type == "text")
    return ModelResult(
        provider="anthropic", model=resp.model, text=text, stop_reason=str(resp.stop_reason),
        input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
        latency_s=round(latency, 3),
        est_cost_usd=estimate_cost(model, resp.usage.input_tokens, resp.usage.output_tokens),
    )


def _call_ollama(model, system, user_text, max_tokens, timeout_s) -> ModelResult:
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user_text}],
        "stream": False,
        "options": {"num_predict": max_tokens},
    }
    req = urllib.request.Request(f"{host}/api/chat", data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            data = json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError) as e:
        raise ProviderError(f"Ollama({host}) 연결 실패: {e}") from e
    # Ollama의 done_reason은 'stop' 또는 'length'이다. 실험대의 공통 어휘로 바꾼다.
    stop = {"stop": "end_turn", "length": "max_tokens"}.get(data.get("done_reason"), "unknown")
    return ModelResult(
        provider="ollama", model=model, text=data.get("message", {}).get("content", ""),
        stop_reason=stop, input_tokens=int(data.get("prompt_eval_count", 0)),
        output_tokens=int(data.get("eval_count", 0)),
        latency_s=round(time.perf_counter() - t0, 3), est_cost_usd=0.0,
    )


def _call_mock(model, system, user_text, max_tokens, timeout_s) -> ModelResult:
    """결정적 모의 응답. 어절 수를 토큰으로 간주하고, max_tokens를 넘으면 잘라 'max_tokens'로 표시한다.
    판정 로직과 기록 형식을 키 없이 시험하려는 것이며, 모델의 판단을 흉내 내지 않는다."""
    words = f"[MOCK] 입력을 받았다: {user_text}".split()
    stop = "end_turn"
    if len(words) > max_tokens:
        words, stop = words[:max_tokens], "max_tokens"
    text = " ".join(words)
    return ModelResult(
        provider="mock", model=model, text=text, stop_reason=stop,
        input_tokens=len((system + " " + user_text).split()), output_tokens=len(words),
        latency_s=0.0, est_cost_usd=0.0,
    )


PROVIDERS = {"anthropic": _call_anthropic, "ollama": _call_ollama, "mock": _call_mock}


def call_model(provider: str, user_text: str, *, model: str | None, system: str,
               max_tokens: int, timeout_s: float) -> ModelResult:
    """실험대의 나머지 부분이 모델을 부르는 유일한 입구."""
    if provider not in PROVIDERS:
        raise ValueError(f"알 수 없는 제공자: {provider}")
    if not user_text.strip():
        raise ValueError("빈 입력은 보내지 않는다.")
    return PROVIDERS[provider](model or DEFAULT_MODELS[provider], system, user_text, max_tokens, timeout_s)


# ---------------------------------------------------------------------------
# 사례 파일과 판정
# ---------------------------------------------------------------------------
REQUIRED_KEYS = {"id", "input"}
ALLOWED_KEYS = REQUIRED_KEYS | {"note", "system", "must_contain_any", "must_not_contain",
                                "max_chars", "expect_stop"}


def load_cases(path: Path) -> list[dict]:
    """JSONL 한 줄이 사례 하나다. 형식이 틀린 줄은 줄 번호와 함께 즉시 거부한다."""
    cases, seen = [], set()
    for no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("//"):
            continue
        try:
            case = json.loads(raw)
        except json.JSONDecodeError as e:
            raise ValueError(f"{path.name} {no}행: JSON 형식 오류 ({e.msg})") from e
        missing = REQUIRED_KEYS - case.keys()
        unknown = case.keys() - ALLOWED_KEYS
        if missing:
            raise ValueError(f"{path.name} {no}행: 필수 키 없음 {sorted(missing)}")
        if unknown:
            raise ValueError(f"{path.name} {no}행: 모르는 키 {sorted(unknown)} (오타인지 확인)")
        if case["id"] in seen:
            raise ValueError(f"{path.name} {no}행: 중복 id '{case['id']}'")
        seen.add(case["id"])
        cases.append(case)
    if not cases:
        raise ValueError("사례가 하나도 없다.")
    return cases


def judge(case: dict, r: ModelResult) -> tuple[bool, list[str]]:
    """사례의 기대 조건을 하나씩 확인하고, 실패 사유를 모두 모아 돌려준다."""
    reasons: list[str] = []
    expect_stop = case.get("expect_stop")
    if expect_stop:
        if r.stop_reason != expect_stop:
            reasons.append(f"종료 사유 {r.stop_reason} (기대 {expect_stop})")
    elif r.stop_reason not in USABLE_STOPS:
        reasons.append(f"종료 사유 {r.stop_reason}: 응답을 그대로 쓰면 안 된다")
    if not r.text.strip():
        reasons.append("빈 응답")
    any_words = case.get("must_contain_any") or []
    if any_words and not any(w in r.text for w in any_words):
        reasons.append(f"포함어 없음 {any_words}")
    for w in case.get("must_not_contain") or []:
        if w in r.text:
            reasons.append(f"금지어 포함 '{w}'")
    if case.get("max_chars") is not None and len(r.text) > case["max_chars"]:
        reasons.append(f"길이 {len(r.text)}자 > {case['max_chars']}자")
    return (not reasons, reasons)


# ---------------------------------------------------------------------------
# 실행과 보고
# ---------------------------------------------------------------------------
def run(cases, provider, model, max_tokens_list, default_system, timeout_s, budget_usd):
    outcomes: list[CaseOutcome] = []
    spent = 0.0
    for mt in max_tokens_list:
        variant = f"max_tokens={mt}"
        for case in cases:
            if budget_usd is not None and spent >= budget_usd:
                outcomes.append(CaseOutcome(case["id"], variant, False, ["예산 초과로 건너뜀"],
                                            error="budget"))
                continue
            try:
                r = call_model(provider, case["input"], model=model,
                               system=case.get("system", default_system),
                               max_tokens=mt, timeout_s=timeout_s)
            except (ProviderError, ValueError) as e:
                outcomes.append(CaseOutcome(case["id"], variant, False, ["호출 실패"], error=str(e)))
                print(f"  [오류] {case['id']} {variant}: {e}", file=sys.stderr)
                continue
            spent += r.est_cost_usd or 0.0
            ok, reasons = judge(case, r)
            outcomes.append(CaseOutcome(case["id"], variant, ok, reasons, result=r))
            mark = "PASS" if ok else "FAIL"
            print(f"  {mark} {case['id']:<14} {variant:<16} stop={r.stop_reason:<11} "
                  f"out={r.output_tokens:<4} {r.latency_s}s", file=sys.stderr)
    return outcomes, spent


def cell(s: str, n: int = 60) -> str:
    s = s.replace("\n", " ").replace("|", "\\|")
    return s if len(s) <= n else s[: n - 1] + "…"


def expected_text(case: dict) -> str:
    parts = []
    if case.get("expect_stop"):
        parts.append(f"stop={case['expect_stop']}")
    if case.get("must_contain_any"):
        parts.append("포함:" + "/".join(case["must_contain_any"]))
    if case.get("must_not_contain"):
        parts.append("금지:" + "/".join(case["must_not_contain"]))
    if case.get("max_chars") is not None:
        parts.append(f"≤{case['max_chars']}자")
    return ", ".join(parts) or "정상 종료"


def write_reports(out_dir: Path, cases, outcomes, spent, meta) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    by_id = {c["id"]: c for c in cases}
    jsonl = out_dir / "results.jsonl"
    with jsonl.open("w", encoding="utf-8") as f:
        for o in outcomes:
            rec = {"meta": meta, "case_id": o.case_id, "variant": o.variant, "passed": o.passed,
                   "reasons": o.reasons, "error": o.error,
                   "result": asdict(o.result) if o.result else None}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    lines = [f"# 실험 결과 — {meta['provider']}/{meta['model']}", "",
             f"- 실행 시각(UTC): {meta['ts']}",
             f"- 설정: {', '.join(meta['variants'])}",
             f"- 추정 비용 합계: ${spent:.6f} (청구 근거는 콘솔 사용량)", ""]
    if meta["provider"] == "mock":
        lines += ["> mock 결과다. 판정 로직 확인용이며 실제 모델 실행 증거가 아니다.", ""]
    lines += ["| 사례 | 설정 | 기대 결과 | 실제 결과(앞부분) | stop | 입력/출력 토큰 | 지연(s) | 판정 | 실패 사유 |",
              "|---|---|---|---|---|---|---|---|---|"]
    for o in outcomes:
        r = o.result
        actual = cell(r.text) if r else cell(o.error or "")
        lines.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
            o.case_id, o.variant, cell(expected_text(by_id[o.case_id]), 40), actual,
            r.stop_reason if r else "-", f"{r.input_tokens}/{r.output_tokens}" if r else "-",
            r.latency_s if r else "-", "통과" if o.passed else "실패", cell("; ".join(o.reasons), 50)))
    lines += ["", "## 설정별 요약", "", "| 설정 | 통과/전체 | 평균 지연(s) | 출력 토큰 합 |", "|---|---|---|---|"]
    for v in meta["variants"]:
        group = [o for o in outcomes if o.variant == v]
        done = [o.result for o in group if o.result]
        avg = round(sum(r.latency_s for r in done) / len(done), 3) if done else "-"
        lines.append(f"| {v} | {sum(o.passed for o in group)}/{len(group)} | {avg} | "
                     f"{sum(r.output_tokens for r in done)} |")
    md = out_dir / "results.md"
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return md, jsonl


def main(argv: list[str] | None = None) -> int:
    load_dotenv(HERE / ".env")
    load_dotenv(HERE.parent / ".env")
    p = argparse.ArgumentParser(description="보완 과제 1-B 모델 응답 실험대")
    p.add_argument("--provider", default=os.environ.get("AGENT_PROVIDER", "mock"), choices=list(PROVIDERS))
    p.add_argument("--model", default=None)
    p.add_argument("--cases", default=str(HERE / "cases.jsonl"))
    p.add_argument("--max-tokens", type=int, nargs="+", default=[400],
                   help="여러 값을 주면 설정별로 모두 돌린다. 예: --max-tokens 30 400")
    p.add_argument("--system", default="너는 간결한 한국어 조수다. 모르는 것은 모른다고 말한다.")
    p.add_argument("--timeout", type=float, default=30.0)
    p.add_argument("--budget-usd", type=float, default=None, help="추정 비용이 이 값을 넘으면 남은 호출을 건너뛴다")
    p.add_argument("--out", default=str(HERE / "runs"))
    args = p.parse_args(argv)

    if any(mt < 1 for mt in args.max_tokens):
        p.error("--max-tokens는 1 이상이어야 한다.")
    if args.provider == "mock":
        print("[안내] mock은 구조 확인용이며 실제 에이전트 실행이 아니다.", file=sys.stderr)
    # 설정 오류는 사례마다 반복해 실패시키지 않고 시작 전에 한 번만 알린다(fail fast).
    if args.provider == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY가 없다. .env.example을 .env로 복사해 키를 넣는다. "
              "키를 코드에 직접 쓰지 않는다.", file=sys.stderr)
        return 3

    cases = load_cases(Path(args.cases))
    model = args.model or DEFAULT_MODELS[args.provider]
    variants = [f"max_tokens={mt}" for mt in args.max_tokens]
    print(f"사례 {len(cases)}개 × 설정 {len(variants)}개 = 호출 {len(cases) * len(variants)}회", file=sys.stderr)

    outcomes, spent = run(cases, args.provider, model, args.max_tokens, args.system,
                          args.timeout, args.budget_usd)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    meta = {"ts": stamp, "provider": args.provider, "model": model, "variants": variants}
    md, jsonl = write_reports(Path(args.out) / f"{stamp}_{args.provider}", cases, outcomes, spent, meta)

    n_pass = sum(o.passed for o in outcomes)
    print(f"\n통과 {n_pass}/{len(outcomes)} | 추정 비용 ${spent:.6f}")
    print(f"표: {md}\n원자료: {jsonl}")
    return 0 if all(o.error is None for o in outcomes) else 2


if __name__ == "__main__":
    sys.exit(main())
