# Kuis Shopee 12.12

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/aziz-prasetyo/kuis-shopee-1212/blob/main/notebooks/colab_runner.ipynb)

Live quiz assistant for **Kuis Shopee 12.12**, powered by **SumoPod Multi-Model AI** with strictly two validated quiz profiles — **`eco_smart`** (default: `gpt-5.6-luna` + `gemini/gemini-3.1-flash-lite`) and **`pay_to_win`** (Pay-to-Win (D-Day 3-Vendor: `G3.5-Flash` + `GPT-5.6-Luna` + `Qwen4-Max`) with automatic Vision fallback) — engineered to run identically on both **local machines** and **Google Colab** runtimes.

## Architecture Highlights

- **Strict 2-Profile Design (`eco_smart` | `pay_to_win`):**
  - **`eco_smart` (Default — Cheap, Fast, & Accurate):** Text-First (`Question + A-D`) with auto-Vision fallback when OCR is incomplete or graphics are detected, `2.6s` stall hedge (`0.5s` grace release), smart `3.6s` non-riddle early release, and `7.1s` zero-result cutoff guard.
  - **`pay_to_win` (D-Day 3-Vendor: G3.5-Flash + GPT-5.6-Luna + Qwen4-Max):** Concurrent 3-provider Tri-Ensemble (`qwen4-max` Alibaba arbiter + `G3.5-Flash` Google + `GPT-5.6-Luna` OpenAI with `G3.1L`/`gpt-4o` Vision fallback) with Smart Arbiter Escalation, symmetric `3.6s` stall backup, `5.8s` split 0-byte cutoff, and 2-of-3 early lock.
- **Epistemic Confidence Calibration & Zero-Leakage Reasoning:** Compact Reason-First JSON schema (`reasoning`, `letter`, `text`, `confidence_tier`, `domain`, `question_type`, `has_alt_interpretation`, `alt_letter`) with `temperature=0.0`, anti-irony confidence caps on riddles/puns (`<= 64%–72%`, `needs_check=True`), `alt_letter` surfacing, and `CONFIDENCE CALIBRATION AUDIT` scoreboard reporting.
- **Zero-`ERR` Recovery & Isolated Capabilities (`MODEL_CAPS`):** 2-Block Structural Card OCR (`QUESTION_BOX` + `OPTION_BOXES[A..D]`), `min_max_tokens=1024` floor on default-thinking models, `STREAM-PARTIAL` reasoning extraction, and per-model HTTP 400 degradation.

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

## Quick Start (Local / D-Day / scrcpy)

| Use Case | Command | Notes |
| --- | --- | --- |
| Local server (`eco_smart`) | `quiz` | Opens `http://localhost:5000/?t=...` (add `--open` to auto-open browser) |
| Live D-Day (`pay_to_win`) | `quiz --dday` | Shortcut for `--profile pay_to_win` (3-Vendor Ensemble) |
| Cloudflare HTTPS tunnel | `quiz --tunnel` | Public `https://...trycloudflare.com/?t=...` URL |
| Module / wrapper fallback | `python -m quiz_assistant` | Or `python scripts/run_server.py` without editable install |
| Windows `scrcpy` mirror | `.\scripts\scrcpy_quiz.ps1` | Supports `-Audio both\|hp\|pc`, `-Snap`, `-MaxSize 0` |

## Commands

### 1. Multi-Session Benchmark Suite (`eco_smart` & `pay_to_win`)
```bash
python scripts/run_benchmark.py --set all --profile eco_smart --search-mode off
python scripts/run_benchmark.py --set all --profile pay_to_win --search-mode off
```

### 2. Low-Cost 15-Model Shootout Probe
```bash
python scripts/probe_cheap_smart.py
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

- `src/quiz_assistant/` — Modular package (`cli.py`, `__main__.py`, `config.py`, `prompts.py`, `ocr_guard.py`, `frame_stability.py`, `sumopod_client.py`, `solver.py`, `benchmark.py`, `server.py`, `tunnel.py`, `templates/index.html`)
- `scripts/` — CLI entrypoints (`run_server.py`, `scrcpy_quiz.ps1`, `run_benchmark.py`, `probe_cheap_smart.py`, `run_local.py`, `export_standalone_ipynb.py`)
- `notebooks/colab_runner.ipynb` — Thin 3-cell Google Colab runner synced from GitHub
- `tests/test_core.py` — Unit tests for parsing, capability isolation, epistemic calibration, Text-First/Vision routing, 2-block OCR, and 2-profile validation
