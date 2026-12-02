# Sleep-Analysis

DATA3800 group project (OsloMet, autumn 2026).

**Question:** can we predict which students sleep too little, and how much do weekly work hours contribute?
The data is from one point in time, so it can show that work and sleep go together, not that work causes short sleep.

**Data:** [NHIS 2024 Sample Adult file](https://www.cdc.gov/nchs/nhis/documentation/2024-nhis.html) (CDC),
a US health survey. Sample: currently enrolled students aged 18-29 (1 085 people). One row is one student.

## Get started

1. Install [uv](https://docs.astral.sh/uv/) (once). It fetches the right Python (3.14.7, set in `.python-version`)
   and the exact package versions in `uv.lock` (pandas, scikit-learn, matplotlib, seaborn and others).
2. In the project folder, run:

```bash
uv sync
```

3. Turn on the notebook filter (once per clone). From then on, every commit keeps the code and the
   output of a notebook but removes its metadata (Python version, kernel, cell run times, run counts),
   so diffs only show real changes. Your file on disk is not touched.

```bash
git config --local include.path ../.gitconfig
```

   **Already cloned the project before this step was added?** Run `git pull`, `uv sync` and the command above.
   To check that it is on, run `git config --get filter.nbstripout.clean`: it should print a line that starts with `uv run`.

4. Open the project folder in VS Code, open `notebooks/01_cleaning.ipynb`, click
   **Select Kernel** (top right) and choose `.venv`. Run all cells. The first run downloads
   the data from the CDC to `data/raw/` and writes `data/processed/clean_dataset.csv`.

You do not need to activate `.venv` yourself. In the terminal, put `uv run` in front of a command.
To only download the data, run `uv run python -m src.data`.

## Run everything

Runs every notebook from top to bottom, in order, and saves the outputs in the notebooks:

```bash
uv run jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb
```

## The agent and its interface

The saved logistic regression (`models/short_sleep_model.joblib`) predicts the probability of short sleep
for one student. A language model, `openai/gpt-oss-120b` on [Groq](https://console.groq.com) (free tier),
turns that number and the student's main factors into a short explanation in plain words.

### Get your own Groq key (once per person, free)

1. Go to [console.groq.com](https://console.groq.com) and sign up or log in (Google, GitHub or e-mail all work).
   No credit card is needed.
2. Open [API Keys](https://console.groq.com/keys) in the menu on the left and click **Create API Key**.
3. Give it a name (for example `sleep-analysis`) and click **Submit**.
4. **Copy the key now** (it starts with `gsk_`). Groq only shows it once. If you lose it, delete it and make a new one.

### Put the key in `.env`

The project has a template, `.env.example`, which shows how `.env` should look. Copy it to `.env`
in the project folder (next to `pyproject.toml`):

```powershell
Copy-Item .env.example .env
```

On Mac or Linux: `cp .env.example .env`. Then open `.env` in VS Code and paste your key after the `=`,
with no quotes or spaces:

```
GROQ_API_KEY=gsk_your_key_here
```

- `.env` is in `.gitignore`, so it never goes into Git. Never put the key in `.env.example`, a notebook or a `.py` file.
- Use VS Code, not Notepad (Notepad can save it as `.env.txt`).
- If a notebook is already open, restart its kernel after you make `.env`, so it reads the key.
- To check that it works: `uv run python -c "from src.agent import client; print(client is not None)"` should print `True`.

### Start the interface

Run this and open http://127.0.0.1:7860:

```bash
uv run python -m src.app
```

Fill in a student and press **Predict**: you get the probability, what pushes it up or down compared with
an average student, and an explanation you can ask follow-up questions about.
`notebooks/04_agent.ipynb` shows the same steps one by one and can also start the interface.

Without a key everything still runs, but the language model's answers are replaced by a short note.
Groq retires models now and then: if you get *model not found*, put a current name from the
[Models page](https://console.groq.com/docs/models) in `MODEL` in `src/agent.py`.

## Folders

```
notebooks/          the analysis, one notebook per step, run in number order
  01_cleaning         raw NHIS file -> data/processed/clean_dataset.csv
  02_eda              exploratory analysis and figures
  03_modelling        baseline and models; saves the chosen model to models/
  04_agent            the GenAI component: the saved model predicts, a language model explains
src/                shared code: paths (config.py), downloading the data (data.py),
                    the agent (agent.py) and its interface (app.py)
data/raw/           the NHIS file, downloaded automatically (not in Git)
data/processed/     clean_dataset.csv (not in Git, made by 01_cleaning)
models/             short_sleep_model.joblib, the saved model the agent uses
docs/               variables.md (every column and its codes) and codebook screenshots
reports/figures/    figures for the report
.env.example        template for .env (your Groq key); copy it to .env and fill in the key
.gitconfig          the notebook filter (removes metadata on commit), turned on in step 3
.gitattributes      applies that filter to every .ipynb file
```

## How we work

All tasks are on the [project board](https://github.com/orgs/DataScience-OsloMet/projects/1). One card is one task.

1. **Take the top card** in **Klar** (the board is sorted by week, so this week's cards come first). Assign yourself and drag it to **In Progress**.
2. **Make a branch** from the latest `main` (use the card's number in the name):

   ```bash
   git switch main
   git pull
   git switch -c 19-baseline
   ```

3. **Do the work.** Before you push, run **Restart and Run All** so the notebook runs from top to bottom.
4. **Push and open a pull request** on GitHub. Write `Closes #19` in the description, and drag the card to **PR**.
5. **Someone else looks at it and merges.** The card moves to **Done** and the issue closes by itself.

Rules:

- Never push straight to `main`.
- Only one person works in a notebook at a time.
- **Klar** holds every card that can be started now. A card waiting for another card stays in **Backlog**
  and moves to **Klar** by itself within an hour after that card is done.

In the code:

- Later notebooks read `data/processed/clean_dataset.csv`, never the raw file.
- New or changed variable: edit its section in `01_cleaning.ipynb` and update `docs/variables.md`.
- Save report figures in `reports/figures/` (`from src.config import FIGURES`).

## If something goes wrong

- **"uv: command not found"**: install uv (step 1) and open a new terminal.
- **"No module named pandas" or "No module named src"**: wrong kernel. Click **Select Kernel** and choose `.venv`.
  If `.venv` is not in the list, run `uv sync` again.
- **"CERTIFICATE_VERIFY_FAILED" when downloading**: the code retries with your operating system's
  certificates and then with curl. If it still fails, download
  [adult24csv.zip](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Datasets/NHIS/2024/adult24csv.zip)
  in your browser, unzip it and put `adult24.csv` in `data/raw/`.
- **"[No answer: GROQ_API_KEY is missing]"**: `.env` is missing, is called `.env.txt`, is not in the project folder,
  or the line is empty. Check it against `.env.example`, then restart the kernel.
- **"[No answer: the language model could not be reached (AuthenticationError)]"**: the key is wrong or deleted.
  Make a new one at [console.groq.com/keys](https://console.groq.com/keys) and paste it into `.env`.
- **"... (RateLimitError)"**: the free tier has a limit per minute and per day. Wait a minute and try again.
