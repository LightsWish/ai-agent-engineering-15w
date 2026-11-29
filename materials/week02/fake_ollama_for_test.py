"""시험용 가짜 Ollama 서버: 실제 Ollama의 /api/chat 응답 모양을 흉내 낸다."""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

LOG = "/tmp/fake_ollama_requests.jsonl"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(body, ensure_ascii=False) + "\n")
        msgs = body["messages"]
        last = msgs[-1]
        user_text = next(m["content"] for m in msgs if m["role"] == "user")
        if last["role"] == "user" and "글자 수" in user_text:
            text = user_text.split(": ", 1)[1]
            msg = {"role": "assistant", "content": "", "thinking": "도구를 써야 한다.",
                   "tool_calls": [{"id": "call_1", "function": {"name": "count_characters",
                                                                "arguments": {"text": text}}}]}
            out = {"message": msg, "done": True, "done_reason": "stop", "prompt_eval_count": 120, "eval_count": 30}
        elif last["role"] == "tool":
            res = json.loads(last["content"])
            content = f"도구 결과: {res}" if "error" not in res else f"도구 오류를 받았다: {res['error']}"
            out = {"message": {"role": "assistant", "content": content}, "done": True,
                   "done_reason": "stop", "prompt_eval_count": 160, "eval_count": 25}
        else:
            out = {"message": {"role": "assistant", "content": "도구 없이 답한다."}, "done": True,
                   "done_reason": "stop", "prompt_eval_count": 40, "eval_count": 8}
        data = json.dumps(out, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
