# 1장 2절 측정: Ollama에 글을 보내 입력 토큰 수(prompt_eval_count)를 본다. Windows PowerShell 5 기준.
# curl.exe는 띄어쓰기가 든 JSON의 따옴표를 망가뜨려 "unexpected EOF"가 나므로 Invoke-RestMethod를 쓴다.
# 사용: .\measure_tokens.ps1 "안녕 안녕 안녕"
param([string]$Text = "안녕")
$body = @{ model = "qwen3.5:4b"; messages = @(@{ role = "user"; content = $Text }); stream = $false; options = @{ num_predict = 5; num_ctx = 2048 } } | ConvertTo-Json -Depth 5
$r = Invoke-RestMethod -Uri http://localhost:11434/api/chat -Method Post -ContentType "application/json; charset=utf-8" -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
"{0}`t입력 토큰 {1}" -f $Text, $r.prompt_eval_count
