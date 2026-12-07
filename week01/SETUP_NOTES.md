# 1주차 로컬 모델 설치와 실행 기록 (2026-11-29)

## 환경
- Windows, NVIDIA GPU, RAM (32 )GB
- Ollama 프로그램: D:\Ollama\app
- 모델 저장 위치: D:\Ollama\models (환경변수 OLLAMA_MODELS)
- 사용 모델: qwen3.5:4b

## 겪은 문제와 해결
| 증상 | 원인 | 해결 |
|---|---|---|
| 'ollama' 인식 안 됨 | 미설치 / 설치 전에 연 창이라 경로 미반영 | 설치 후 새 창을 열거나 $env:Path에 추가 |
| Invoke-WebRequest 무반응 | 진행 표시 없이 느림 | curl.exe -L -o 로 받기 |
| 여러 줄 붙여넣기 시 `>>` | 한꺼번에 실행되어 오류 위치를 알기 어려움 | 한 줄씩 실행 |
| HTTP 500 Internal Server Error | qwen3.5:9b 메모리 부족(out-of-memory) | qwen3.5:4b로 전환 |

## 실행 결과
| 제공자/모델 | 설정 | 결과 | 해석 |
|---|---|---|---|
| mock/mock-echo | 기본 | stop=end_turn, in=15, out=12, 0.0s | 구조 확인용, 실제 모델 아님 |
| ollama/qwen3.5:9b | 기본 | HTTP 500 | 메모리 부족으로 모델 로드 실패 |
| ollama/qwen3.5:4b | max_tokens 300 | stop=length, in=51, out=300, 22.0s | 생각 과정이 한도를 다 써서 잘림 |
| ollama/qwen3.5:4b | max_tokens 1500 | stio = stop | out = 1264, 34.9s |

## 배운 점
- Ollama는 모델이 아니라 모델을 돌리는 프로그램이다. 모델 크기는 노트북 메모리에 맞춰 고른다.
- HTTP 200이 아니어도(500), 200이어도(stop=length) 응답을 그대로 쓰면 안 되는 경우가 있다. 종료 사유를 확인해야 한다.
- HTTP 500은 응답 품질 문제가 아니라 실행 환경 문제이므로, 평가에서 사례 실패와 따로 센다.
