# Benchmark & Observability Report — Day 14

**Họ tên:** Đặng Đức Minh — `2A202603886`  
**Ngày chạy:** 2026-11-26  
**Môi trường:** Windows 11 + WSL2 Ubuntu 24.04 (Python 3.12.3, `os.name == posix`), Docker Desktop 29.2.1

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | `< 500 ms` | Đảm bảo 95% người dùng nhận phản hồi dưới 0.5 giây (~150–220ms baseline + retrieval), tránh để tail latency làm chậm trải nghiệm chat. |
| Error rate `/ask` | `< 2.0 %` | Cho phép error budget 2% để chịu được lỗi upstream LLM ngẫu nhiên (`MOCK_ERROR_RATE=0.01`), cảnh báo sớm nếu lỗi tăng bất thường. |
| Accuracy trên golden dataset | `>= 80 %` (mục tiêu `100 %` sau sửa KB) | Chặn deploy nếu chất lượng trả lời giảm (regression) khi thay đổi prompt, model hoặc knowledge base. |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.48 | 188.5 | 220.7 | 1685.2 | 0.33% | PASS |
| 10 | 42.04 | 190.0 | 219.1 | 1686.8 | 0.33% | PASS |
| 50 | 105.05 | 199.4 | 283.4 | 1718.5 | 0.00% | PASS |
| 100 | 56.36 | 616.2 | 4234.0 | 4762.7 | 0.67% | FAIL |

**Nhận xét:** RPS có tăng tuyến tính theo concurrency không? Vì sao?

RPS **chỉ tăng gần tuyến tính ở mức thấp** (từ 1 → 10: `4.48 → 42.04 req/s`, gần x9.4; lên 50 đạt `105.05 req/s`) nhưng **sụt giảm mạnh khi lên concurrency 100** (`56.36 req/s`) trong khi p50 vọt từ `199.4 ms` lên `616.2 ms` và p95 vọt lên `4234.0 ms`. Nguyên nhân là khi vượt quá khả năng xử lý đồng thời của 1 process uvicorn + giới hạn kết nối/event loop scheduling trên máy local, các request phải xếp hàng chờ (queueing delay), làm throughput bão hoà rồi giảm và latency tăng vọt.

### 2.2 Tail latency (`--requests 300 --concurrency 20`)

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 191.1 | 222.8 | 237.2 |
| 0.03 (mặc định) | 278.0 | 1663.7 | 1714.2 |
| 0.1 | 365.9 | 1695.5 | 1710.1 |

**Nhận xét:** Chỉ số nào nhạy nhất với request chậm? Vì sao SLO không nên đặt theo average?

**p99** (và **p95** khi tỷ lệ chậm vượt 5% hoặc rơi vào đúng 5% chậm nhất) nhạy nhất với request chậm: ở `MOCK_SLOW_RATE=0.03`, `avg` chỉ tăng từ `191.1 ms` lên `278.0 ms` (+86.9 ms), nhưng `p99` nhảy vọt gấp ~7.2 lần lên `1714.2 ms`. Ở `MOCK_SLOW_RATE=0.1`, `p95` cũng tăng vọt lên `1695.5 ms` trong khi `avg` mới là `365.9 ms`. Đặt SLO theo average sẽ **che giấu nhóm người dùng đang phải chờ gần 2 giây**, dẫn đến đánh giá sai chất lượng trải nghiệm thực tế.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 56.5 | 109.3 | 113.7 |
| Tổng cost (USD) | $0.000396 | $0.000764 | $0.000790 |
| Cost / câu đúng (USD) | $0.00039555 | $0.00003639 | $0.00003436 |
| Quality gate | FAIL | PASS | PASS |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` (và đồng bộ sang `production/utils/mock_llm.py`) với từ khoá `["jwt"]` giải thích JWT vs API key. |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry vào `KNOWLEDGE_BASE` với từ khoá `["hpa", "kubernetes", "autoscal"]` giải thích Kubernetes HPA scale theo CPU, memory hoặc custom metrics. |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

Agent v2 thêm bước retrieval (RAG) và đưa context vào prompt nên tốn gần gấp đôi token mỗi câu (`109.3–113.7` vs `56.5` tokens) và latency p95 tăng nhẹ (`213.4–217.8 ms` vs `184.4 ms`), tổng chi phí tăng gần 2 lần. Tuy nhiên accuracy tăng từ `4.3%` lên `91.3%` (và `100.0%` sau khi bổ sung KB), giúp **cost trên mỗi câu trả lời đúng giảm hơn 11 lần** (`$0.00003436` so với `$0.00039555`).

**Quality gate trong CI:** Đã cấu hình workflow [.github/workflows/eval.yml](.github/workflows/eval.yml) chạy `python eval/run_eval.py --url http://localhost:8000 --min-accuracy 0.85`. Khi kiểm thử chạy v1 đối chiếu với `--baseline reports/eval_v2.json`, lệnh phát hiện 20 câu regression (`Accuracy: 4.3% vs 91.3%`), in `Quality gate ... ❌ FAIL` và trả về **exit code `1`**, chặn PR không thể merge.

---

## 4. Observability stack (production)

### 4.1 Screenshot & Trả lời Exercise 7.4

- [x] Dashboard Grafana khi đang có tải: [screenshots/grafana-dashboard.png](screenshots/grafana-dashboard.png)
- [x] Một trace chậm trong Jaeger: [screenshots/jaeger-slow-trace.png](screenshots/jaeger-slow-trace.png)
- [x] Một trace lỗi trong Jaeger: [screenshots/jaeger-error-trace.png](screenshots/jaeger-error-trace.png)
- [x] Trang Alerts của Prometheus với các alert đang **firing**: [screenshots/prometheus-alert-firing.png](screenshots/prometheus-alert-firing.png)

**Trả lời Exercise 7.4:**
1. **p95 vs avg:** Trong lúc có tải hỗn hợp / chậm, khoảng cách lớn giữa `avg` và `p95`/`p99` phản ánh rõ phần đuôi tail latency do các call LLM chậm gây ra.
2. **Nginx load balancing:** Panel Requests/s theo instance cho thấy Nginx chia đều traffic qua `agent_cluster` (dùng `resolver 127.0.0.11 valid=10s` và `server agent:8000 resolve` để tự nhận diện các replica khi scale).
3. **Input tokens/s > Output tokens/s:** Do v2 nhồi thêm `SYSTEM_PROMPT` + tài liệu retrieve từ `KNOWLEDGE_BASE` vào prompt đầu vào, số token input (~80–95 tokens) luôn lớn hơn câu trả lời ngắn gọn ở output (~45–55 tokens).
4. **`curl -i http://localhost:8080/metrics`:** Trả về **`404 Not Found`** vì `nginx/nginx.conf` chủ động chặn `location = /metrics { return 404; }` để không lộ thông tin nội bộ ra ngoài, chỉ cho Prometheus scrape trực tiếp trong mạng nội bộ `obs_net`.

### 4.2 Thí nghiệm "phá hệ thống"

Unit test alert rule bằng `promtool test rules /p/alert_rules_test.yml` đạt `SUCCESS`. Khi inject fault đồng thời (`LLM_MODEL=mock-llm-large`, `MOCK_ERROR_RATE=0.2`, `MOCK_SLOW_RATE=0.3`) với Locust 30 users:

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` (`19.76% > 5%`) | ~105s (`pending` ở 44s, `for: 1m`) | Golden Signals → Error rate; HTTP requests by status (`5xx`) |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` (`1.92s > 1s`) | ~145s (`pending` ở 44s, `for: 2m`) | Latency & Traffic → p95/p99; LLM p95 |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` (`$11.44–$18.18/giờ > $2/giờ`) | ~29s (vượt ngưỡng `$2/hr` ngay dưới tải cao) | Golden Signals → Cost/h; LLM Cost USD/giờ |
| E | `AGENT_VERSION=v1` | Không có alert nào firing | Không firing | Retrieval hit ratio mất, tokens/s giảm, bảng `agent_info` đổi sang `v1` |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

Các alert hạ tầng (error rate, latency, `up == 0`, cost) chỉ đo lường sức khoẻ kỹ thuật chứ không biết nội dung câu trả lời đúng hay sai. Để phát hiện lỗi giảm chất lượng như bật nhầm `v1`:
1. Chạy **Eval + Quality Gate** (`run_eval.py`) trên golden dataset trong CI/CD trước mỗi lần deploy hoặc chạy định kỳ trên production.
2. Theo dõi các **metric chất lượng nghiệp vụ** như *retrieval hit ratio*, *user feedback/thumbs-down rate*, và *LLM-as-judge score* trên mẫu traffic thực.

*(Ghi chú thêm về Nginx 504: nếu agent treo quá `proxy_read_timeout` ở Nginx, Nginx trả `504` trước khi request kịp hoàn tất ở agent nên counter metric của agent không ghi nhận lỗi đó — cần giám sát thêm access log/metric ở tầng Load Balancer và synthetic check từ bên ngoài.)*

### 4.3 Debug bằng trace

Trace chậm đã kiểm tra trong Jaeger (`service=observable-agent`):

- `trace_id`: `29d9a9913df787e5371be9fcbce6636e`
- Tổng thời gian (`POST /ask`): **2059.36 ms** (`agent.run`: `2055.77 ms`, `agent.retrieve_context`: `19.84 ms`)
- Span chiếm nhiều thời gian nhất: **`chat mock-llm-large`** (**2035.70 ms**, **98.85%**)
- Dòng log tương ứng (tìm theo `trace_id` trong `docker compose -p k5-day14-observability logs agent`):

```json
{"ts": "2026-11-26T08:13:22.282821+00:00", "level": "INFO", "service": "observable-agent", "instance": "d90882dd5682", "event": "llm_call", "trace_id": "29d9a9913df787e5371be9fcbce6636e", "span_id": "55013a180a4dff40", "request_id": "76a34cd72ec5", "model": "mock-llm-large", "agent_version": "v2", "input_tokens": 95, "output_tokens": 55, "cost_usd": 0.000788, "llm_ms": 1995.1}
```

Trace lỗi đối chiếu (`trace_id`: `31c0b9a09eaf7ad1c28ad2ec85469fe8`, span `chat mock-llm-large` lỗi `LLMError: Upstream LLM error: 503 Service Unavailable (mock)` trong `240.32 ms`):

```json
{"ts": "2026-11-26T08:14:52.290255+00:00", "level": "INFO", "service": "observable-agent", "instance": "d90882dd5682", "event": "llm_error", "trace_id": "31c0b9a09eaf7ad1c28ad2ec85469fe8", "span_id": "de01eead6f330e41", "request_id": "45904a688947", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Số liệu lấy từ `benchmark-results/scale_1_stats.csv` và `benchmark-results/scale_3_stats.csv` (dòng `Aggregated` — `POST /ask` + `GET /health`):

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 65.54 | 190 | 320 | 1700 | 79 / 7798 (1.01%) |
| 3 | 65.67 | 190 | 280 | 1700 | 59 / 7830 (0.75%) |

*(Riêng `POST /ask`: scale 1 đạt `59.48 req/s`, p50 `200 ms`, p95 `340 ms`, p99 `1700 ms`; scale 3 đạt `59.36 req/s`, p50 `200 ms`, p95 `290 ms`, p99 `1700 ms`.)*

**Giải thích kết quả:** Scale có cải thiện p95 không? Nút thắt nằm ở đâu?

Scale từ 1 lên 3 instance chỉ giảm nhẹ p95 của `POST /ask` từ `340 ms` xuống `290 ms` (Aggregated `320 ms` → `280 ms`), trong khi `RPS` (`~65.6 req/s`), `p50` (`190 ms`) và `p99` (`1700 ms`) gần như không đổi. Nguyên nhân:
1. Locust mô phỏng 100 user có `wait_time = between(0.5, 2)` nên tổng tải sinh ra chỉ khoảng ~65 req/s, chưa bão hoà 1 instance (vì FastAPI chạy async non-blocking `asyncio.sleep`).
2. **Nút thắt chính nằm ở latency của LLM call** (`~120–180 ms` bình thường và `+1500 ms` tail latency ở `MOCK_SLOW_RATE=0.03`), chiếm >90% thời gian xử lý mỗi request — tăng số instance agent không làm lời gọi LLM phía upstream chạy nhanh hơn.

---

## 6. Kết luận

- 3 điều học được về benchmark & observability:
  1. Không bao giờ chỉ dựa vào latency trung bình (`avg`) — `p95`/`p99` mới bộc lộ tail latency ảnh hưởng thật tới người dùng.
  2. Observability hạ tầng (Prometheus + Grafana + Jaeger + JSON log gắn `trace_id`) giúp khoanh vùng nhanh nút thắt là do LLM upstream hay code ứng dụng, nhưng không thay thế được **eval chất lượng** trên golden dataset.
  3. Scale ngang giúp tăng sức chịu tải và tính sẵn sàng (HA), nhưng không giảm được latency nếu nút thắt nằm ở external LLM API.
- Nếu đưa agent này lên production thật, cần thêm:
  - Alert cho tỉ lệ lỗi `502`/`504` tại Nginx/Load Balancer và **synthetic monitoring** (probe gọi `/ask` định kỳ từ bên ngoài).
  - Metric/alert cho chất lượng trả lời (retrieval hit ratio thấp bất thường, tỷ lệ fallback/empty answer) và tích hợp **Alertmanager** gửi cảnh báo qua Slack/PagerDuty.
