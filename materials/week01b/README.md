# week01b — 보완 과제 1-B: 모델 응답 실험대(harness)

1주차 학습 목표(Python에서 실제 모델에 요청을 보내고 응답을 받는 최소 구조)를 다른 구현으로 다시 다루는 보완 과제이다. 1주차 `agent_v0.py`는 질문 하나에 응답 하나를 주고받았다. 이 과제의 `harness.py`는 **사례 묶음(cases.jsonl)을 여러 설정으로 돌리고, 응답의 종료 사유와 기대 조건으로 통과 여부를 판정해 표로 남긴다.** 2주차 도구 호출로 넘어가기 전에 "모델 응답을 그대로 믿지 않고 계약으로 확인하는 습관"을 만드는 것이 목적이다.

## 파일
| 파일 | 역할 |
|---|---|
| `harness.py` | 실험대 본체(제공자 anthropic / ollama / mock) |
| `cases.jsonl` | 기본 사례 6개 — 직접 4개 이상 추가한다 |
| `check_harness.py` | API 키 없이 돌리는 자가 점검(14개 항목) |
| `requirements.txt`, `.env.example`, `.gitignore` | 의존성·환경변수 견본·커밋 제외 목록 |
| `ADR-001b-response-contract.md` | 설계 결정 기록 양식 |
| `EVAL.md` | 평가표 양식(기대·실제·통과 여부) |
| `EXPLAIN.md` | 3분 설명 질문 3개와 선택 강의 노트 |
| `SOURCE_NOTES.md` | 1차 출처 읽기 기록 |

## 저장소 배치
```
ai-agent-engineering-15w/
├── .gitignore          ← 이 폴더의 .gitignore 내용을 루트에 합친다
├── week01/             ← 1주차 agent_v0.py
└── week01b/            ← 이 과제
```

## 실행 순서
```bash
# 0) 저장소 루트에서 가상환경 (Python 3.10 이상)
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r week01b/requirements.txt
cd week01b

# 1) 키 없이 점검 — 14/14 통과가 나와야 한다
python check_harness.py
python harness.py --provider mock --max-tokens 8 400

# 2) 키 설정 (코드에 직접 쓰지 않는다)
cp .env.example .env               # Windows: copy .env.example .env

# 3) 실제 모델 실행 — 예산 상한을 반드시 건다
python harness.py --provider anthropic --max-tokens 30 400 --budget-usd 0.05

# (대안) Ollama 로컬 모델
ollama pull gemma4
python harness.py --provider ollama --max-tokens 30 400
```
결과는 `runs/<시각>_<제공자>/results.md`(표)와 `results.jsonl`(원자료)에 저장된다. `runs/`는 커밋하지 않으며, 제출용 한 벌만 `runs_sample/`로 복사해 올린다.

## 비용 감각
기본 사례 6개 × 설정 2개 = 호출 12회이다. Haiku 5.5의 공개 단가 하한(입력 0.10달러, 출력 0.50달러 / 100만 토큰)으로 계산하면 출력이 호출당 400토큰을 다 써도 12회 합계가 약 0.003달러 이하이다. 실제 단가는 가격 페이지와 콘솔 사용량으로 확인한다. `--budget-usd`는 추정치 기준의 안전장치일 뿐 청구 한도가 아니다.

## 커밋 전 점검
- `git status`에 `.env`, `runs/`, 학생 자료가 보이지 않는다.
- `git grep -n "sk-ant"` 결과가 비어 있다.
- `cases.jsonl`에 실제 학생 이름·학번이 없다(가상 자료와 가명 ID만 쓴다).
