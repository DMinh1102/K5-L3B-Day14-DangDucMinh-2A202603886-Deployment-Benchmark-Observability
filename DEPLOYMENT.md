# Deployment Information

> **Lưu ý:** Điền `<YOUR_PUBLIC_URL>` và chụp 3 ảnh (`screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png`) sau khi deploy `06-lab-complete/` lên Railway hoặc Render (cùng với managed Redis).

## Public URL

`https://<YOUR_PUBLIC_URL>`

## Platform

Railway / Render (deploy từ thư mục `06-lab-complete/`)

## Test Commands (CP6 — Tự kiểm tra)

Đặt biến môi trường trước khi chạy:

```bash
export BASE="https://<YOUR_PUBLIC_URL>"
export AGENT_API_KEY="<YOUR_AGENT_API_KEY>"

curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"     # Expected: 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"      # Expected: 200
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'   # Expected: 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'   # Expected: 200
```

## Environment Variables Set (trên nền tảng, không ghi secret vào Git)

- `PORT` (nền tảng tự cấp hoặc `8000`)
- `ENVIRONMENT=production`
- `AGENT_API_KEY` (secret đặt trên dashboard/CLI)
- `REDIS_URL` (trỏ tới Redis service trên nền tảng)
- `RATE_LIMIT_PER_MINUTE=10`
- `DAILY_BUDGET_USD=1.0`
- `MONTHLY_BUDGET_USD=10.0`

## Screenshots

- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
