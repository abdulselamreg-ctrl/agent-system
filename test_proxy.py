import json, requests, os

url = "http://127.0.0.1:4000/v1/messages"
payload = {
    "model": "claude-3-5-sonnet-20241022",
    "messages": [{"role": "user", "content": "hi"}]
}
headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {os.getenv('ANTHROPIC_API_KEY', 'sk-nvidia-nim')}"
}
resp = requests.post(url, headers=headers, json=payload)
print("status", resp.status_code)
print(resp.text)