# Kuis Shopee 12.12

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aziz-prasetyo/kuis-shopee-1212/blob/main/notebooks/colab_runner.ipynb)

Live quiz assistant for **Kuis Shopee 12.12**, powered by **SumoPod Multi-Model AI** (defaulting to `gemini/gemini-3.8-flash` primary + `gpt-4.1-mini` fast-rescue, with selectable profiles for `gpt-6-luna`, `claude-haiku-5-5`, `gemini/gemini-3.5-flash-lite`, and `deepseek-v4.1-flash-1017`), engineered to run identically on both **local machines** and **Google Colab High-RAM** runtimes without manual code copy-paste.

## Architecture Highlights

- **Model-Agnostic Profiles & Parameter Filtering:** Select among `gemini_pro` (default), `gpt6_fast`, `haiku_balanced`, `gemini_lite`, and `deepseek_legacy`. Provider-specific flags (`reasoning_effort`, DeepSeek `thinking` extra_body, `stream_options`, `response_format`) are filtered per model family and independently degraded per model on HTTP 400.
- **Proactive OCR Pre-Search (1-Turn Grounded Vision):** Reuses zero-quota `PersistentTesseract` text to detect quoted lyrics/clues or general media/fact cues (`lirik`, `lagu`, `penyanyi`, `film`, `sutradara`, `idiom`, `kepanjangan`), concurrently querying **LRCLIB**, Indonesian/English **Wikipedia**, and non-DDG web backends (with WSL SSL circuit breaker), and injects `[EXTERNAL VERIFICATION EVIDENCE]` into Turn-1 Vision (`tools` omitted) for 1-turn grounded accuracy.
- **Streaming + Zero-`ERR` 4-Tier Resolution (`stream=True`):** Launches Hold-for-Primary Fast-Rescue (`gpt-4.1-mini`) at `t = 3.2s` inside the `7.9s` hard deadline, resolving strictly via `PRIMARY`/`PRIMARY+WEB` -> `HEDGE-RESCUE` (`<= 68%`, `needs_check=True`) -> `STREAM-PARTIAL` (`<= 55%`, `needs_check=True`) -> `LOW-CONF-FALLBACK` (`35%`, `needs_check=True`) without returning HTTP 500 `ERR` on valid screens.
- **Zero-Quota Guards & D-Day UI:** Visual dHash cache (ignoring top 24% timer area), `[544, 1280]` ViT resolution alignment, white-card auto-cropper, 500ms stabilization FSM, `WASPADA / PERLU CEK` confidence alerts + warning ding, auto ID/EN TTS, and live SumoPod `/v2/user/info` balance tracking.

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

### 1. Multi-Model Shootout Probe (Recommended) & DeepSeek Legacy Probe
```bash
python scripts/probe_models.py
# Or legacy DeepSeek-only probe:
python scripts/probe_sumopod.py
```

### 2. Dual Benchmark Suite (Set A + Set B)
```bash
python scripts/run_benchmark.py --set both --profile gemini_pro --search-mode off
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
