#!/usr/bin/env python3
"""Export a self-contained standalone nbformat v4 .ipynb bundling src/quiz_assistant."""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
PKG_DIR = ROOT_DIR / "src" / "quiz_assistant"


def build_standalone_notebook() -> dict:
    """Create a 3-cell standalone Colab notebook embedding all package sources."""
    embedded_files: dict[str, str] = {}
    for p in sorted(PKG_DIR.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            rel = p.relative_to(ROOT_DIR).as_posix()
            embedded_files[rel] = base64.b64encode(p.read_bytes()).decode("ascii")

    bootstrap_code = (
        "import base64, os, subprocess, sys\n"
        "from getpass import getpass\n"
        "from pathlib import Path\n\n"
        "subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', "
        "'openai>=1.50.0', 'httpx>=0.27.0', 'flask>=3.0.0', 'pillow>=10.0.0', 'numpy>=1.24.0', 'python-dotenv>=1.0.0', 'ddgs>=7.0.0'])\n"
        "subprocess.run('apt-get update -qq && apt-get install -y -qq tesseract-ocr tesseract-ocr-ind tesseract-ocr-eng', "
        "shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n\n"
        f"EMBEDDED_FILES = {json.dumps(embedded_files, indent=2)}\n"
        "BASE_DIR = Path('/content/kuis_shopee_standalone')\n"
        "for rel_path, b64_data in EMBEDDED_FILES.items():\n"
        "    target = BASE_DIR / rel_path\n"
        "    target.parent.mkdir(parents=True, exist_ok=True)\n"
        "    target.write_bytes(base64.b64decode(b64_data))\n\n"
        "sys.path.insert(0, str(BASE_DIR / 'src'))\n"
        "try:\n"
        "    from google.colab import userdata\n"
        "    k = (userdata.get('SUMOPOD_API_KEY') or '').strip()\n"
        "    if k: os.environ['SUMOPOD_API_KEY'] = k\n"
        "except Exception:\n"
        "    pass\n"
        "if not os.environ.get('SUMOPOD_API_KEY'):\n"
        "    os.environ['SUMOPOD_API_KEY'] = getpass('Masukkan SUMOPOD_API_KEY: ').strip()\n"
        "print('Standalone workspace ready:', BASE_DIR)\n"
    )

    bench_code = (
        "from quiz_assistant.config import DEFAULT_PROFILE, DEFAULT_SEARCH_MODE, load_api_key\n"
        "from quiz_assistant.sumopod_client import SumoPodClient\n"
        "from quiz_assistant.solver import QuizSolver\n"
        "from quiz_assistant.benchmark import run_dual_benchmark\n\n"
        "client = SumoPodClient(api_key=load_api_key())\n"
        "solver = QuizSolver(client=client)\n"
        "run_dual_benchmark(solver, which='both', profile_key=DEFAULT_PROFILE, search_mode=DEFAULT_SEARCH_MODE)\n"
    )

    server_code = (
        "import socket, threading\n"
        "from quiz_assistant.config import DEFAULT_PROFILE, DEFAULT_SEARCH_MODE, MODEL_PROFILES, load_api_key\n"
        "from quiz_assistant.sumopod_client import SumoPodClient\n"
        "from quiz_assistant.solver import QuizSolver\n"
        "from quiz_assistant.server import create_app\n"
        "from quiz_assistant.tunnel import run_cloudflare_tunnel\n\n"
        "client = SumoPodClient(api_key=load_api_key())\n"
        "solver = QuizSolver(client=client)\n"
        "app, token, _ = create_app(solver=solver, default_profile=DEFAULT_PROFILE, default_search_mode=DEFAULT_SEARCH_MODE)\n"
        "with socket.socket() as s:\n"
        "    s.bind(('127.0.0.1', 0))\n"
        "    port = s.getsockname()[1]\n"
        "threading.Thread(target=lambda: app.run(host='127.0.0.1', port=port, threaded=True, use_reloader=False), daemon=True).start()\n"
        "run_cloudflare_tunnel(port=port, session_token=token, profile_label=MODEL_PROFILES[DEFAULT_PROFILE]['label'])\n"
    )

    def _cell(src: str) -> dict:
        return {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [ln + "\n" for ln in src.splitlines()],
        }

    return {
        "nbformat": 4,
        "nbformat_minor": 0,
        "metadata": {
            "colab": {"provenance": []},
            "kernelspec": {"name": "python3", "display_name": "Python 3"},
            "language_info": {"name": "python"},
        },
        "cells": [_cell(bootstrap_code), _cell(bench_code), _cell(server_code)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Export standalone Colab .ipynb")
    parser.add_argument(
        "--output",
        default=str(ROOT_DIR / "dist" / "kuis_shopee_1212_standalone.ipynb"),
        help="Output .ipynb path",
    )
    args = parser.parse_args()
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    nb = build_standalone_notebook()
    out_path.write_text(json.dumps(nb, indent=2), encoding="utf-8")
    print(f"Exported standalone notebook: {out_path} ({len(nb['cells'])} cells)")


if __name__ == "__main__":
    main()
