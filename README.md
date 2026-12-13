# Kuis Shopee 12.12 Assistant

> **Unofficial, at your own risk.** Independent helper for the Kuis Shopee 12.12 quiz, using SumoPod AI models. Not affiliated with Shopee, SumoPod, or any other platform or brand. **We - the authors, contributors, and maintainers - will not be held responsible for any actions taken by the relevant platforms or brands, including the imposition of sanctions against you** (warnings, restrictions, suspensions, or penalties on your accounts), or for any loss from using this tool. Follow each platform's rules.

**Reads the quiz on your phone screen and shows the best answer - big, fast, with voice.**

![Illustration of the assistant screen with a sample (made-up) answer](docs/images/screen-example.png)

## How it works

![Four steps: share phone screen, app reads question, AI models answer, big answer shown](docs/images/how-it-works.png)

1. Mirror your phone to your computer. Share that window with the app.
2. The app reads question + choices A-D.
3. AI models answer and check each other.
4. You get a big answer: letter, text, confidence %, backup option, voice.

Handles text, maths, picture/emoji puzzles, lyrics, and Indonesian wordplay jokes.

## Quick start

Need: computer with Python 3.12+, phone with the quiz, SumoPod API key (below).

```bash
git clone <address-of-this-repository>
cd <repository-folder-name>
python3 -m venv .venv
# Windows: .venv\Scripts\activate    Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env   # then paste your key (see API key below)
quiz --open
```

Then:

1. Click **Warm-up**.
2. Mirror the phone. Click **Select Phone Screen**, pick the phone window, move the cursor out of it.
3. Mode **Auto** answers by itself. **Semi**: press `Space`. **Manual**: adjust sliders yourself.
4. Tap the shown choice - or enable **Auto-Click Answer** in Settings.

No-install option: open `notebooks/colab_runner.ipynb` in a browser notebook service, run Cells 1-3, open the printed address in your computer browser, then follow the steps above.

Full guide: [User Guide](docs/USER_GUIDE.md)

## API key (required)

No key, no answers. Get it from your SumoPod account ([sumopod.com](https://sumopod.com)). Each question uses a little balance - see **BALANCE** at the top of the app.

- Own computer: set `SUMOPOD_API_KEY=<your-key>` in `.env`.
- Browser notebook: add it in the service's secret store, using the exact name in the notebook - or type it when asked.
- Never share the key or commit `.env`.

## Eco-Smart or Pay-to-Win?

| | Eco-Smart (default) | Pay-to-Win |
| --- | --- | --- |
| Answers | 1 fast model; a 2nd checks hard questions | 3 models vote at once |
| Cost | Lower | Higher |
| Start | `quiz` | `quiz --dday` |

Switch any time in Settings -> AI Profile.

## Features

| Feature | Note |
| --- | --- |
| Confidence % / NEEDS CHECK | Low confidence = check the backup option |
| Backup option | 2nd choice + short reason, under the answer |
| Voice | Letter + answer, letter only, or ding only (Settings) |
| Auto-Click (off default) | Taps the answer on your phone; needs USB debugging |
| Night Turbo | Fast night model, text only, 8 PM-8 AM local |
| Web Search | Off (fast, default) / Auto / Always (slow) |
| Spectator pause | Stop/Start buttons save balance while watching |
| Warm-up, Reset | Pre-connect before a game; fresh counter between games |

## Problems?

| Problem | Fix |
| --- | --- |
| No answers / key missing | Set `SUMOPOD_API_KEY` in `.env`, restart |
| Balance low/zero | Top up SumoPod, click **Warm-up** |
| Question not read | Bigger mirror window, cursor out, Manual sliders |
| Slow | Web Search **Off**, check internet, **Warm-up** |
| No voice | Click the page once, then **Test Voice** |
| Page won't open | Open the printed `localhost:5000` address, or `--port 5050` |

## Good to know

- Only the screen you share is read and sent to SumoPod. Nothing else on your phone.
- AI answers can be wrong - trust **NEEDS CHECK** + backup option on joke/trick questions.
- Platform/brand actions (including sanctions against you) are outside our control - see the note at the top.

---

<details>
<summary>Developers: commands and layout</summary>

```bash
quiz --dday                 # Pay-to-Win
quiz --tunnel               # public HTTPS tunnel URL too
quiz --profile eco_smart --search auto --open
python -m quiz_assistant    # same flags
.venv/bin/pytest -q --tb=short
python scripts/run_benchmark.py --set all --profile eco_smart --search-mode off
```

- `src/quiz_assistant/` - app code and page (`templates/index.html`)
- `scripts/` - helpers, incl. the Windows mirroring script
- `notebooks/colab_runner.ipynb` - browser notebook runner
- `docs/USER_GUIDE.md`, `tests/test_core.py` - guide and tests
- Optional `.env` keys: see `.env.example`
</details>
