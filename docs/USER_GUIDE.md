# User Guide - Kuis Shopee 12.12 Assistant

Short and simple. No coding needed.

> **Unofficial, at your own risk.** Independent helper for the Kuis Shopee 12.12 quiz, using SumoPod AI models. Not affiliated with Shopee, SumoPod, or any other platform or brand. **We - the authors, contributors, and maintainers - will not be held responsible for any actions taken by the relevant platforms or brands, including the imposition of sanctions against you** (warnings, restrictions, suspensions, or penalties on your accounts), or for any loss from using this tool. Follow each platform's rules.

![The assistant screen (illustration with made-up choices)](images/screen-example.png)

## What it does

Watches your phone screen, reads each question + choices A-D, asks AI models, shows the best answer in big text (voice optional). Done in a few seconds per question.

![How it works in 4 steps](images/how-it-works.png)

## API key (required)

No key, no answers.

- Get it from your SumoPod account: [sumopod.com](https://sumopod.com)
- Each question uses a little SumoPod balance. **BALANCE** (top of app) shows what is left.
- Never share it. Never upload `.env`.

Put it in `.env` as `SUMOPOD_API_KEY=<your-key>`, or in your browser notebook's secret store under the exact name shown in the notebook.

## Setup (own computer, one time)

Need Python 3.10+ ([official downloads page](https://www.python.org/downloads/), tick "Add to PATH" on Windows).

```bash
git clone <address-of-this-repository>
cd <repository-folder-name>
python3 -m venv .venv
# Windows: .venv\Scripts\activate    Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env   # paste your key here
quiz --open            # browser opens; keep the terminal running
```

No install? Open `notebooks/colab_runner.ipynb` in a browser notebook service, add the key secret (or type it when asked), run Cells 1-3, open the printed address in your computer browser.

## Daily use

1. Start app. Click **Warm-up**.
2. Mirror phone to computer (any mirroring tool; Windows helper is in `scripts/`).
3. Click **Select Phone Screen**, pick the phone window, move cursor out of it.
4. **Auto** = answers alone. **Semi** = press `Space`. **Manual** = sliders + button.
5. Tap the shown answer yourself, or turn on **Auto-Click**.
6. Between games: **Reset**. Only watching: **Stop Spectator** (saves balance).

## Reading the answer

- **Big letter + text** = tap this.
- **Confidence %** = how sure the models are.
- **NEEDS CHECK** = not sure. Look at the backup.
- **Backup option** = 2nd choice + short reason.
- **Reason box** = one short explanation, in the question's language.

Confidence is not a guarantee. Joke/trick questions cause most mistakes.

## Settings (short)

- **AI Profile:** Eco-Smart (cheaper, default) or Pay-to-Win (3 models vote). Details: README table.
- **Web Search:** Off = fastest. Auto/Always = slower, searches online.
- **Voice:** letter + answer / letter only / ding only. Try **Test Voice** (click page first).
- **Night Turbo:** fast night model, text only, 8 PM-8 AM local.
- **Auto-Click:** app taps for you. Needs USB debugging on phone. Off by default.
- **Auto-Lock White Card:** leave on. Manual sliders only if reading fails.

Top bar: **BALANCE**, connection (TLS/LIVE), clock. Bottom box = live log (ignore unless troubleshooting).

## Problems?

| Problem | Fix |
| --- | --- |
| Key missing / no answers | Set `SUMOPOD_API_KEY` in `.env`, restart |
| Balance 0 | Top up SumoPod, click **Warm-up** |
| "Waiting for question" | Share the right phone window, cursor out of it |
| Text cut off/misread | Bigger window; Manual mode sliders |
| Slow | Web Search **Off**; check internet |
| Wrong answer | Check confidence + backup; NEEDS CHECK = weigh backup |
| No voice | Click page once; **Test Voice** |
| Auto-Click won't tap | USB debugging on? Toggle on? Click **Refresh** |
| Page won't open | Use printed `localhost:5000` address, or `--port 5050` |
| Notebook address dead | Open it in computer browser; re-run Cell 3 |

Stuck? Copy the last lines from the **Live Terminal** box at the bottom.

## Privacy and responsibility

- Only the window you share is read and sent to SumoPod. Not your photos/messages/other apps.
- Tunnel links contain a private token. Treat them like passwords.
- **Responsibility:** unofficial and independent - not affiliated with Shopee, SumoPod, or any other platform or brand. **We will not be held responsible for any actions taken by the relevant platforms or brands, including the imposition of sanctions against you**, or for any loss from using this tool. Their rules are outside our control. Use at your own risk.
