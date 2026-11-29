"""qwen3.5:4b가 실제로 읽는 토큰을 한 조각씩 보여 준다.

준비(한 번만):  python -m pip install tokenizers
실행:           python tok_view.py

Hugging Face에서 Qwen/Qwen3.5-4B의 tokenizer.json(약 13MB)만 내려받는다. 모델 본체는 받지 않는다.
결과는 화면과 tok_view_result.txt 두 곳에 남는다.
"""
from tokenizers import Tokenizer

# Ollama가 생각 모드(기본값)에서 모델에 넘기는 글의 모양. Qwen3.5-4B의 chat_template.jinja를 따른다.
def wrap(user_text: str) -> str:
    return f"<|im_start|>user\n{user_text}<|im_end|>\n<|im_start|>assistant\n<think>\n"

CASES = [  # (보낸 글, 노트북에서 측정한 prompt_eval_count)
    ("안녕", 12),
    ("안녕 안녕 안녕", 14),
    ("안녕 안녕 안녕 안녕 안녕 안녕 안녕 안녕 안녕 안녕", 21),
    ("빛의소원", 14),
]


def show(piece_id: int, tok: Tokenizer) -> str:
    text = tok.decode([piece_id], skip_special_tokens=False)
    if "\ufffd" in text:                       # 한 글자가 여러 토큰에 걸쳐 쪼개진 경우
        raw = tok.id_to_token(piece_id)
        return f"(글자 조각 {raw})"
    return text.replace("\n", "\\n").replace(" ", "␣")


def main():
    tok = Tokenizer.from_pretrained("Qwen/Qwen3.5-4B")
    lines = []
    for text, measured in CASES:
        ids = tok.encode(wrap(text), add_special_tokens=False).ids
        lines.append(f"\n=== 보낸 글: {text!r}   토큰 {len(ids)}개 / 노트북 측정 {measured}"
                     f"  -> {'일치' if len(ids) == measured else '불일치'}")
        for n, i in enumerate(ids, 1):
            lines.append(f"  {n:>2}. id={i:<7} {show(i, tok)}")
    out = "\n".join(lines)
    print(out)
    with open("tok_view_result.txt", "w", encoding="utf-8") as f:
        f.write(out)
    print("\n저장: tok_view_result.txt")


if __name__ == "__main__":
    main()
