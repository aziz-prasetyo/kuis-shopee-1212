# Kuis Shopee 12.12

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aziz-prasetyo/kuis-shopee-1212/blob/main/notebooks/colab_runner.ipynb)

Live quiz assistant for **Kuis Shopee 12.12**, powered by **DeepSeek V4.1 Flash** (`deepseek-v4.1-flash-1017` with automatic failover to `deepseek-v4.1-flash-1017:tencent`) via **SumoPod AI**, engineered to run identically on both **local machines** and **Google Colab High-RAM** runtimes without manual code copy-paste.

## Architecture Highlights

- **Single-Model + Fast Failover (7.6s Hard Deadline):** Calls `deepseek-v4.1-flash-1017` via the official `openai` Python SDK + shared `httpx.Client` keep-alive pool (`1.2s` connect timeout). On transient `503`/`502`/`429` or fast connect errors with `>= 2.2s` remaining, immediately fails over on a fresh socket to `deepseek-v4.1-flash-1017:tencent` (with a 90s circuit breaker on repeated 503s).
- **Isolated Per-Model Capabilities (`MODEL_CAPS`):** Automatic HTTP 400 degradation (`tool_choice_forced` -> `search` -> `json_schema` -> `json_object` -> `reasoning_effort` -> `thinking` -> `vision` to high-contrast Tesseract OCR fallback) never disables working features on the primary model.
- **Client-Side Conditional Web Search (`auto` / `always` / `off`):** Standard OpenAI `function` tool calling (`web_search` backed by DuckDuckGo `ddgs` + Indonesian/English Wikipedia fallback, 1.6s timeout, bounded 1-round loop inside the 7.6s deadline) with static cache-stable system prompts and `json_object` output by default.
- **Zero-Quota Guards & D-Day UI:** In-memory `PersistentTesseract` guard (`libtesseract` + subprocess fallback), visual dHash cache (ignoring top 24% timer area), white-card auto-cropper, 500ms stabilization FSM, calibrated confidence badges, auto ID/EN TTS, and live SumoPod `/v2/user/info` balance tracking.

## Environment Setup

1. Copy `.env.example` to `.env` (or set Colab Secrets):
   ```bash
   cp .env.example .env
   ```
   Set `SUMOPOD_API_KEY` (and optionally `GITHUB_TOKEN` in Colab Secrets if the repository is private).
2. Local installation:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   pip install -e .
   ```

## Commands

### 1. SumoPod Capability & Latency Probe
```bash
python scripts/probe_sumopod.py
```

### 2. Dual Benchmark Suite (Set A + Set B)
```bash
python scripts/run_benchmark.py --set both --profile deepseek_primary --search-mode auto
```

### 3. Local D-Day Server
```bash
python scripts/run_local.py --port 5000
# Optional HTTPS public tunnel:
python scripts/run_local.py --port 5000 --tunnel
```

### 4. Google Colab Runner
Open [`notebooks/colab_runner.ipynb`](notebooks/colab_runner.ipynb) (or click the **Open in Colab** badge above) and run Cells 1 -> 2 -> 3 sequentially.

## Project Structure

- `src/quiz_assistant/` — Modular package (`config.py`, `prompts.py`, `ocr_guard.py`, `sumopod_client.py`, `solver.py`, `benchmark.py`, `server.py`, `tunnel.py`, `templates/index.html`)
- `scripts/` — CLI entrypoints (`probe_sumopod.py`, `run_local.py`, `run_benchmark.py`, `export_standalone_ipynb.py`)
- `notebooks/colab_runner.ipynb` — Thin 3-cell Google Colab runner synced from GitHub
- `tests/test_core.py` — Unit tests for parsing, capability isolation, failover, calibration, zero-leakage, and white-card cropping
- `Kuis_Final_Produksi_D_Day_v6_1.ipynb` / `kuis_final_produksi_d_day_v6_1.py` / `kuis_shopee_1212.ipynb` — Baseline reference files preserved
