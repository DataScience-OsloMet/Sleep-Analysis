"""The GenAI agent: the saved model predicts, the language model explains.

Used by notebooks/04_agent.ipynb and the interface in src/app.py.
The key is read from GROQ_API_KEY in .env (project root). Without it everything
still runs, but the language model's answers are replaced by a short note.
"""

import os

import joblib
import numpy as np
import pandas as pd
from dotenv import find_dotenv, load_dotenv
from groq import Groq

from src.config import MODELS

load_dotenv(find_dotenv(usecwd=True))

MODEL = "openai/gpt-oss-120b"  # if you get "model not found", pick a current one at console.groq.com/docs/models
NO_KEY = "[No answer: GROQ_API_KEY is missing]"

_api_key = os.environ.get("GROQ_API_KEY")
client = Groq(api_key=_api_key) if _api_key else None

SYSTEM = (
    "You explain sleep predictions to university students in simple English. "
    "Use only the numbers you are given. "
    "This is a statistical association, not a cause. "
    "Do not give medical advice. Keep it to 3-4 sentences."
)


# ---------------------------------------------------------------- language model

def _chat(messages: list[dict]) -> str:
    if client is None:
        return NO_KEY
    response = client.chat.completions.create(model=MODEL, messages=messages, temperature=0.2)
    return response.choices[0].message.content


def ask(prompt: str, system: str = SYSTEM) -> str:
    """Send one prompt to the language model and return its answer."""
    return _chat([{"role": "system", "content": system}, {"role": "user", "content": prompt}])


class Dialog:
    """A conversation with the language model that remembers earlier messages."""

    def __init__(self, system: str = SYSTEM):
        self.messages = [{"role": "system", "content": system}]

    def say(self, text: str) -> str:
        self.messages.append({"role": "user", "content": text})
        answer = _chat(self.messages)
        self.messages.append({"role": "assistant", "content": answer})
        return answer


# ---------------------------------------------------------------- the saved model

# NHIS codes -> words (docs/variables.md and docs/codebook/). The model sees codes;
# the language model only ever sees the words, so it cannot read a scale backwards.
FREQUENCY = {1: "daily", 2: "weekly", 3: "monthly", 4: "a few times a year", 5: "never"}
ACTIVITY = {1: "inactive", 2: "insufficiently active", 3: "sufficiently active"}
FOOD = {1: "high", 2: "marginal", 3: "low", 4: "very low"}
SEX = {1: "male", 2: "female"}
KIDS = {0: "no children", 1: "1 child", 2: "2 children", 3: "3 or more children"}

# The fields the user fills in, and how each one is described in words.
DESCRIBE = {
    "age": lambda v: f"is {v:.0f} years old",
    "sex": lambda v: f"is {SEX[v]}",
    "weekly_work_hours": lambda v: f"works {v:.0f} hours a week" if v else "does not work",
    "depression_frequency": lambda v: f"feels depressed {FREQUENCY[v]}",
    "anxiety_frequency": lambda v: f"feels worried, nervous or anxious {FREQUENCY[v]}",
    "activity_guideline_status": lambda v: f"is physically {ACTIVITY[v]}",
    "food_security": lambda v: f"has {FOOD[v]} food security",
    "kids_household": lambda v: f"has {KIDS[v]} in the family",
}

MIN_EFFECT = 0.01  # contributions smaller than this (in log-odds) are too small to mention

_model = None


def load_model():
    """The logistic regression pipeline saved by 03_modelling.ipynb."""
    global _model
    if _model is None:
        _model = joblib.load(MODELS / "short_sleep_model.joblib")
    return _model


def predict(profile: dict) -> dict:
    """Predict short sleep for one student and find what drives it.

    `profile` maps column names to NHIS codes. Columns left out are filled in by the
    pipeline's imputer (median, or most common value), the same way as missing survey answers.

    Returns the probability and the user's own fields sorted by how much they push
    this student's probability up (positive) or down (negative), in log-odds.
    """
    model = load_model()
    row = pd.DataFrame([{col: profile.get(col, np.nan) for col in model.feature_names_in_}])
    prob = float(model.predict_proba(row)[0, 1])

    preprocess, clf = model.named_steps["preprocess"], model.named_steps["model"]
    z = preprocess.transform(row)
    z = (z.toarray() if hasattr(z, "toarray") else np.asarray(z))[0]
    names = [n.removeprefix("num__") for n in preprocess.get_feature_names_out()]
    contrib = pd.Series(z * clf.coef_[0], index=names)
    contrib = contrib[[c for c in DESCRIBE if c in profile]].sort_values(ascending=False)

    factors = [(col, DESCRIBE[col](profile[col]), float(c)) for col, c in contrib.items()]
    return {"probability": prob, "factors": factors}


def explanation_prompt(result: dict, n: int = 3) -> str:
    """Turn a prediction into a prompt with words, not codes."""
    up = [text for _, text, c in result["factors"] if c > MIN_EFFECT][:n]
    down = [text for _, text, c in reversed(result["factors"]) if c < -MIN_EFFECT][:n]
    lines = [f"The model gives this student a {result['probability']:.0%} probability "
             "of sleeping under 7 hours a night.",
             "The student " + "; ".join(text for _, text, _ in result["factors"]) + "."]
    if up:
        lines.append("Compared with an average student in the data, the things that raise "
                     "the probability most: " + "; ".join(up) + ".")
    if down:
        lines.append("The things that lower it most: " + "; ".join(down) + ".")
    lines.append("Explain this simply to the student.")
    return " ".join(lines)


def explain(profile: dict) -> tuple[dict, str]:
    """Predict for one student and let the language model explain it in plain words."""
    result = predict(profile)
    return result, ask(explanation_prompt(result))
