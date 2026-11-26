# Day 14 Lab — Mission Answers (K5-L3B)

> **Học viên:** Đặng Đức Minh — `2A202603886`  
> **Repo:** `K5-L3B-Day14-DangDucMinh-2A202603886-Deployment-Benchmark-Observability`

---

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns phát hiện trong `01-localhost-vs-production/develop/app.py`

1. **Hardcoded secrets trong source code (dòng 17–18):** `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"`. Đẩy lên GitHub sẽ lộ ngay thông tin nhạy cảm.
2. **Log lộ secret ra stdout (dòng 34):** `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` in thẳng API key ra console/log.
3. **Không có cấu hình qua biến môi trường (dòng 21–22, 52):** `DEBUG = True`, `MAX_TOKENS = 500`, `port=8000` đều bị gán cứng thay vì đọc từ `os.getenv(...)` theo nguyên tắc 12-Factor.
4. **Dùng `print()` thay vì structured logging (dòng 33–38, 48):** Khó lọc theo mức (`INFO`/`ERROR`), không có timestamp chuẩn hay định dạng JSON để hệ thống thu thập log (Loki/Datadog) phân tích.
5. **Thiếu health check endpoint (`/health`, `/ready`):** Nền tảng cloud (Railway, Render, Kubernetes) không biết process còn sống hay đã sẵn sàng nhận traffic để restart hoặc route traffic.
6. **Bind `host="localhost"` và bật `reload=True` (dòng 51, 53):** `localhost` chặn kết nối từ bên ngoài container (cần `0.0.0.0`), còn `reload=True` lãng phí tài nguyên và không an toàn trong production.
7. **Không xử lý graceful shutdown (`SIGTERM` / `lifespan`):** Khi container dừng, request đang xử lý có thể bị ngắt đột ngột.

### Exercise 1.2: Kết quả chạy bản `develop` và `production`

**Bản `develop`** (`curl -sS -i -X POST "http://localhost:8000/ask?question=Hello"`):

```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:39:48 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

*(Lưu ý: bản `develop` nhận `question` qua query param; gửi JSON body sẽ bị `422`.)*

**Bản `production`** (`GET /health` và `POST /ask` nhận JSON):

```json
{"status":"ok","uptime_seconds":0.3,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:39:50.815583+00:00"}
{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","model":"gpt-4o-mini"}
```

### Exercise 1.3: Bảng so sánh `develop/app.py` vs `production/app.py`

| Feature | Develop (`develop/app.py`) | Production (`production/app.py` & `config.py`) | Tại sao quan trọng? |
|---|---|---|---|
| **Config & Secrets** | Hardcode `OPENAI_API_KEY`, `DATABASE_URL`, `DEBUG = True`, `port=8000` (dòng 17–22, 52) | `Settings` dùng `os.getenv(...)` trong `config.py` (dòng 17–35) + `validate()` fail-fast khi `ENVIRONMENT=production` thiếu key (dòng 37–46) | Thay đổi được cấu hình theo từng môi trường (`dev`/`staging`/`prod`) mà không sửa code; tránh lộ secret lên Git. |
| **Health Check** | Không có `/health` hay `/ready` | Có `GET /health` (liveness, dòng 135–149) và `GET /ready` (readiness trả `503` khi chưa sẵn sàng, dòng 152–161) | Orchestrator/Load Balancer biết khi nào container sống và khi nào sẵn sàng nhận traffic. |
| **Logging** | `print(f"[DEBUG] ...")` và in luôn secret (dòng 33–38) | `logging.basicConfig` định dạng JSON + `json.dumps({"event": ...})` (dòng 28–31, 111–122), không log secret | Log JSON dễ parse, tìm kiếm, tạo cảnh báo và bảo vệ thông tin nhạy cảm. |
| **Shutdown** | Không xử lý `SIGTERM` / lifecycle | Dùng `lifespan` context manager (dòng 39–68) đặt `is_ready = False` trước khi thoát + đăng ký `signal.signal(signal.SIGTERM, handle_sigterm)` (dòng 180–189) | Hoàn thành request đang xử lý trước khi tắt container, tránh lỗi 502/đứt kết nối cho người dùng. |
| **Network & Server** | `host="localhost"`, `port=8000`, `reload=True` (dòng 51–53) | `host=settings.host` (`0.0.0.0`), `port=settings.port` (từ `PORT`), `reload=settings.debug` (dòng 194–199) | `0.0.0.0` cho phép nhận traffic từ Docker/cloud proxy; `PORT` động tương thích Railway/Render. |

---

## Part 2: Docker

### Exercise 2.1: Phân tích `02-docker/develop/Dockerfile`

1. **Base image:** `python:3.11` (bản đầy đủ của Debian + Python ~1 GB).
2. **Working directory:** `/app` (`WORKDIR /app`).
3. **Tại sao `COPY 02-docker/develop/requirements.txt .` và `RUN pip install ...` đứng trước `COPY 02-docker/develop/app.py .`?**  
   Để tận dụng **Docker layer cache**. `requirements.txt` ít thay đổi hơn mã nguồn `app.py`; khi chỉ sửa code Python, Docker tái sử dụng layer đã cài dependencies mà không phải tải và cài lại toàn bộ thư viện.
4. **`CMD` vs `ENTRYPOINT` khác nhau thế nào?**  
   `ENTRYPOINT` cố định lệnh thực thi chính của container (khó bị ghi đè ngoài ý muốn), còn `CMD` cung cấp lệnh hoặc tham số mặc định có thể bị ghi đè dễ dàng khi chạy `docker run <image> <command>`.

### Exercise 2.2: Build và chạy container bản `develop`

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker run -d --rm -p 8000:8000 --name k5-p2-dev my-agent:develop
curl -sS -X POST "http://localhost:8000/ask?question=What+is+Docker"
```

Kết quả trả về từ container:

```json
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 2.3: So sánh kích thước image `develop` vs `production`

Đo bằng `docker images` (và `docker image inspect`):

- `my-agent:develop`: **1.67 GB**
- `my-agent:advanced`: **240 MB**
- **Chênh lệch:** giảm **~85.6%** (`(1.67 GB - 240 MB) / 1.67 GB ≈ 85.6%`)

**Multi-stage build giảm dung lượng ở đâu?**
- **Stage 1 (`builder`, `python:3.11-slim`):** Cài `gcc`, `libpq-dev` để biên dịch các package Python và cài dependencies vào `/root/.local` qua `pip install --user`.
- **Stage 2 (`runtime`, `python:3.11-slim`):** Chỉ `COPY --from=builder /root/.local` cùng mã nguồn `main.py` và `utils/mock_llm.py`, chạy bằng non-root user `appuser`. Toàn bộ compiler (`gcc`), header C (`libpq-dev`) và cache build bị bỏ lại ở stage 1, vừa giảm mạnh dung lượng vừa thu hẹp bề mặt tấn công bảo mật.

### Exercise 2.4: Docker Compose Stack (`02-docker/production/`)

**Sơ đồ kiến trúc các service:**

```text
Client ──▶ Nginx (:80 / :443, rate limit + security headers)
               │
               ▼
         Agent (:8000, internal network) ──┬──▶ Redis (:6379, session/rate limit)
                                           └──▶ Qdrant (:6333, vector DB cho RAG)
```

- `agent` phụ thuộc (`depends_on` với `condition: service_healthy`) vào `redis` và `qdrant`; cả 4 service giao tiếp qua bridge network `internal`, chỉ `nginx` mở port ra host.

**Kết quả test qua Nginx (`http://localhost`):**

- `GET http://localhost/health`:
  ```json
  {"status":"ok","uptime_seconds":0.7,"version":"2.0.0","timestamp":"2026-11-26T07:43:02.665955"}
  ```
- `POST http://localhost/ask` (`{"question":"Explain microservices"}`):
  ```json
  {"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
  ```

---

## Part 3: Cloud Deployment

### Exercise 3.1 & 3.2: Deploy Agent Part 6 (`06-lab-complete/`)

- **Public URL:** `https://day14-ai-agent-p1tj.onrender.com` (xem thêm [DEPLOYMENT.md](DEPLOYMENT.md) và ảnh trong `screenshots/`)
- **So sánh `railway.toml` vs `render.yaml`:**
  - `railway.toml` dùng định dạng TOML ngắn gọn cho một service (`[build] builder = "DOCKERFILE"`, `[deploy] healthcheckPath = "/health"`, `restartPolicyType = "ON_FAILURE"`), còn biến môi trường và Redis add-on thường cấu hình qua dashboard hoặc Railway CLI (`railway variables set`).
  - `render.yaml` (Render Blueprint) dùng YAML mang tính Infrastructure-as-Code đầy đủ hơn: khai báo cả danh sách `services:` (`type: web`, `runtime: docker`, `healthCheckPath: /health`) lẫn `envVars:` trực tiếp trong file, hỗ trợ `generateValue: true` (tự sinh secret an toàn) hoặc `sync: false` (nhập thủ công trên dashboard để không hardcode secret vào Git), và có thể khai báo kèm managed Redis/Postgres trong cùng Blueprint.

### Exercise 3.3: Phân tích CI/CD pipeline GCP Cloud Run (`03-cloud-deployment/production-cloud-run/`)

1. **`cloudbuild.yaml`** định nghĩa pipeline 4 bước tự động khi push lên `main`: (1) `test` chạy `pytest` trong container `python:3.11-slim`; (2) `build` dựng Docker image gắn tag `$COMMIT_SHA` và `:latest` (tận dụng `--cache-from`); (3) `push` đẩy image lên Container Registry (`gcr.io/$PROJECT_ID/ai-agent`); (4) `deploy` chạy `gcloud run deploy` triển khai lên Cloud Run (`asia-southeast1`, `min-instances=1`, `max-instances=10`, memory `512Mi`, inject secret từ GCP Secret Manager qua `--set-secrets`).
2. **`service.yaml`** mô tả cấu hình Knative/Cloud Run dạng declarative IaC (autoscaling `minScale: "1"`, `maxScale: "10"`, `containerConcurrency: 80`, giới hạn CPU/RAM, biến môi trường + `secretKeyRef` từ Secret Manager, và `livenessProbe` `/health` + `startupProbe` `/ready`).

---

## Part 4: API Security

### Exercise 4.1: API Key Authentication (`04-api-gateway/develop/`)

- API key được kiểm tra trong dependency `verify_api_key` dùng `APIKeyHeader(name="X-API-Key", auto_error=False)` và inject vào `POST /ask` qua `Depends(verify_api_key)`. Thiếu header → `401`, sai key → `403`. Rotate key bằng cách cập nhật biến môi trường `AGENT_API_KEY` (hoặc hỗ trợ danh sách key cũ + mới trong giai đoạn chuyển tiếp) rồi restart/reload service.

**Output `curl -i` (không có key → `401`):**

```http
HTTP/1.1 401 Unauthorized
date: Thu, 26 Nov 2026 07:39:53 GMT
server: uvicorn
content-length: 67
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```

**Output `curl -i` (có `X-API-Key: secret-key-123` → `200`):**

```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:39:53 GMT
server: uvicorn
content-length: 114
content-type: application/json

{"question":"Hello","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

### Exercise 4.2 & 4.3: JWT Authentication & Rate Limiting (`04-api-gateway/production/`)

- Lấy token bằng `POST /auth/token` với tài khoản `student` / `demo123` (role `user`, giới hạn **10 requests / 60 giây**; role `admin` là **100 requests / 60 giây**).
- `rate_limiter.py` dùng thuật toán **Sliding Window** lưu `deque` các timestamp theo `user_id`: mỗi request loại bỏ các timestamp cũ hơn `now - 60`, nếu `len(window) >= max_requests` thì trả `429` kèm `Retry-After` và các header `X-RateLimit-*`.

**Output `curl -i` với JWT hợp lệ (`200`, đã che token):**

```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:39:57 GMT
server: uvicorn
content-length: 215
content-type: application/json
vary: Origin
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"question":"Explain JWT","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","usage":{"requests_remaining":9,"budget_remaining_usd":2.1e-05}}
```

**Kết quả vòng lặp vượt 10 request/phút (`429`, đã che token `Bearer <REDACTED>`):**

```text
req 1 -> HTTP 200 (requests_remaining: 8)
...
req 9 -> HTTP 200 (requests_remaining: 0)
req 10 -> HTTP 429 {"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

```http
HTTP/1.1 429 Too Many Requests
date: Thu, 26 Nov 2026 07:39:58 GMT
server: uvicorn
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795678859
retry-after: 59
content-length: 98
content-type: application/json
vary: Origin
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

### Exercise 4.4: Cost Guard (`cost_guard.py`)

- **Cách hoạt động:** Trước khi gọi LLM, `check_budget()` kiểm tra chi phí đã dùng trong ngày/tháng (lưu trong Redis theo key ngày/tháng để mọi worker/instance dùng chung); nếu đạt hoặc vượt `DAILY_BUDGET_USD` / `MONTHLY_BUDGET_USD` thì chặn ngay bằng HTTP **`402 Payment Required`**. Sau khi LLM trả lời, `record_cost(input_tokens, output_tokens)` tính tiền theo đơn giá input/output per 1K tokens rồi cộng dồn nguyên tử vào Redis (`INCRBYFLOAT`) kèm TTL tự động hết hạn.
- **Vì sao cần cả Rate Limit lẫn Cost Guard?** Rate limit kiểm soát **tốc độ** request (chống spam/DDoS theo req/phút), nhưng một request hợp lệ với prompt rất dài hoặc nhiều lần gọi vẫn có thể đốt sạch ngân sách LLM; Cost Guard bảo vệ **ngân sách tiền** tích luỹ theo token.

---

## Part 5: Scaling & Reliability

### Exercise 5.1 & 5.2: Health Check (`/health` vs `/ready`) & Graceful Shutdown

- **`GET /health` (Liveness probe):** Kiểm tra process còn sống không. Phải luôn trả `200` khi process hoạt động (kể cả khi Redis tạm mất kết nối), để nền tảng không rơi vào vòng lặp restart container vô ích khi dependency ngoài gặp sự cố.
- **`GET /ready` (Readiness probe):** Kiểm tra agent có đủ điều kiện nhận traffic chưa (ví dụ ping Redis thành công). Nếu mất kết nối Redis → trả **`503`**, load balancer sẽ tạm ngừng chuyển traffic mới vào instance này mà không kill container.
- **Graceful shutdown (`SIGTERM`):** Khi nhận `SIGTERM`, app ngừng nhận request mới, đợi các request in-flight xử lý xong (trả `200` đầy đủ), đóng connection Redis/DB rồi thoát với exit code `0`.

### Exercise 5.3–5.5: Stateless Design & Load Balancing (`05-scaling-reliability/production/`)

- **Tại sao state trong RAM bị hỏng khi chạy nhiều instance?** Khi scale lên 3 instance sau Nginx load balancer (round-robin), request 1 vào `instance-A` (lưu lịch sử hội thoại vào RAM của `A`), nhưng request 2 có thể được Nginx gửi sang `instance-B` — nơi không có dữ liệu đó. Chuyển toàn bộ session/history, rate limit và cost counter sang **Redis** giúp mọi instance đều stateless và đọc/ghi cùng một nguồn dữ liệu chung.

**Kết quả chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` + `python test_stateless.py` (cổng `8080`, endpoint `POST /chat`):**

```text
============================================================
Stateless Scaling Demo
============================================================

Session ID: 762c59b3-6f4a-4e8f-be51-ea222ba65d21

Request 1: [instance-edf388]
Request 2: [instance-3c7c28]
Request 3: [instance-edf388]
Request 4: [instance-ddac2f]
Request 5: [instance-3c7c28]

------------------------------------------------------------
Total requests: 5
Instances used: {'instance-edf388', 'instance-ddac2f', 'instance-3c7c28'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

Nginx đã chia 5 request sang cả 3 instance (`instance-edf388`, `instance-3c7c28`, `instance-ddac2f`), và `GET /chat/{session_id}/history` vẫn đọc đủ toàn bộ 10 message (5 câu hỏi + 5 câu trả lời) nhờ lưu trong Redis.

---

## Part 6: Final Project — Kết quả `check_production_ready.py`

Chạy trong `06-lab-complete/` trên WSL2 (`os.name == posix`) với Docker đang chạy:

```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

- Kích thước Docker image build thực tế: **69 MB** (`< 500 MB`).
- Graceful shutdown `docker stop`: **exit code 0, 0.7s** (`< 10s`).

---

## AI Log

| Hạng mục | Đã hỏi / nhờ AI hỗ trợ | Kết quả nhận được | Tự kiểm tra & chỉnh sửa |
|---|---|---|---|
| **Part 6 (`06-lab-complete/`)** | Triển khai các `TODO` theo 12 tiêu chí của `check_production_ready.py` (config env, auth `401`, Redis client + `/ready` `503`, sliding-window rate limit `429`, cost guard `402`, JSON logging, lifespan shutdown, multi-stage Dockerfile non-root, Compose, `.dockerignore`, `.env.example`, `railway.toml`, `render.yaml`). | Bộ code hoàn chỉnh trong `06-lab-complete/app/` và các file cấu hình Docker/deploy. | Chạy `python check_production_ready.py` trong WSL2 + Docker, đạt **PASS 12/12 (43/43 checks)**, image `69 MB`, `docker stop` `0.7s`. |
| **Parts 1, 2, 4, 5 (`MISSION_ANSWERS.md`)** | Chạy kiểm chứng các bài mẫu trong WSL2/Docker và tổng hợp bảng so sánh, kiến trúc, giải thích. | Toàn bộ output thực tế từ curl, `docker images`, `docker compose`, và `test_stateless.py`. | Đối chiếu trực tiếp từng dòng code trong `01-`..`05-` và che token JWT trước khi ghi vào bài. |
