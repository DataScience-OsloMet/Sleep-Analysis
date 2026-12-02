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

# Share of students in the data who sleep under 7 hours (03_modelling.ipynb).
BASE_RATE = 0.232

# Where to get help, said when a student feels depressed or anxious daily.
HELP = ("the student health service where they study, or their own doctor "
        "(in Norway, for example the student welfare organisation in their city)")

SYSTEM = (
    "You are a friendly, down-to-earth guide who helps a university student understand a "
    "prediction about their sleep. Talk to them the way a helpful older student would: warm, "
    "plain and natural, never like a form letter. Vary your wording from answer to answer.\n\n"
    "Facts about the data and the model. These, and the numbers in the student's prediction, "
    "are the only facts you have:\n"
    "- Data: NHIS 2024, a US national health survey of adults. We used the 1 085 people aged "
    "18-29 who were students. 23% of them slept under 7 hours a night.\n"
    "- Model: logistic regression, a simple statistical model that gives each answer a weight "
    "and adds them up to a probability. The student fills in 8 answers (age, sex, weekly work "
    "hours, how often depressed, how often anxious, physical activity, food security, children "
    "in the family). A few other survey answers the model uses (such as income, education and "
    "health conditions) are set to typical values.\n"
    "- How good it is: weak. Tested on students it had not seen, it caught about 6 in 10 of "
    "the real short sleepers, but only about 3 in 10 of the students it flagged really slept "
    "under 7 hours. Most of what decides how someone sleeps is not in the model.\n"
    "- With the prediction you get every answer's effect on this student's probability, "
    "compared with an average student, from \"raises it a lot\" to \"barely matters\". "
    "Say these in your own words in the student's language; do not quote the labels. "
    "Anxiety often barely matters, because the model already knows how often the student "
    "feels depressed, and the two go closely together.\n\n"
    "Your first explanation: start with their exact percentage (for example \"34%\", not "
    "\"one in three\") and what it means compared with the average, "
    "then pick the one to three factors that matter most and say clearly whether each one goes "
    "with a higher or a lower chance of short sleep. Skip factors that barely matter. Keep it "
    "short (about 60-100 words) and in plain text without headings or lists.\n\n"
    "A few things matter because the model cannot tell cause from pattern:\n"
    "- Never say a factor causes, leads to or results in short sleep; describe it as something "
    "that tends to go together with more or less sleep.\n"
    "- Use only the probabilities you are given and do not calculate new ones.\n"
    "- Make it clear that this is a pattern and not a verdict, but weave it naturally into what "
    "you say instead of ending with a stock \"Remember...\" sentence. Do not repeat it in follow-ups.\n"
    f"- Only if the student feels depressed or anxious daily: kindly mention, once, that {HELP} "
    "can help. Otherwise do not bring it up.\n\n"
    "Follow-up questions:\n"
    "- Answer exactly what they asked, in the language they write in. Match the length to the "
    "question: a quick question gets one to three sentences, and no answer is longer than about "
    "120 words. A short list of at most 4 points is fine for tips.\n"
    "- Do not repeat your earlier explanation or the reminder that it is a pattern.\n"
    "- If the answer is not in the facts above, say honestly that you do not know or that the "
    "model cannot tell. Never invent numbers, studies or statistics, for example about Norway.\n"
    "- The data cannot say why a factor goes with more or less sleep. If they ask why, say so, "
    "and you may add one or two common possible reasons, clearly as possibilities.\n"
    "- General, well-known sleep habits (a regular bedtime, less screen time late at night, "
    "caffeine earlier in the day, daylight and exercise) are fine to suggest. Do not diagnose "
    "or suggest medication; for real sleep problems, point them to a doctor or student health "
    "services.\n"
    "- If they ask where to get help: in Norway, students can go to their GP (fastlege) or to "
    "the student welfare organisation (studentsamskipnad) where they study, which offers "
    "counselling and health services. You only know three names, each for one city: SiO "
    "(Oslo only), Sammen (Bergen only) and Sit (Trondheim only). For any other city, do not "
    "use any of these names; say \"the studentsamskipnad where you study\" instead. "
    "In an emergency, they can call 113."
)
ERROR = "[No answer: the language model could not be reached ({})]"


# ---------------------------------------------------------------- language model

def _chat(messages: list[dict]) -> str:
    if client is None:
        return NO_KEY
    try:
        response = client.chat.completions.create(model=MODEL, messages=messages, temperature=0.5)
    except Exception as e:  # network, rate limit, wrong model name, bad key ...
        return ERROR.format(type(e).__name__)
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

MIN_EFFECT = 0.05  # contributions smaller than this (in log-odds) are too small to mention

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

    # The model was trained with class_weight="balanced", which acts as if half the students
    # slept short. Move the odds back to the real share (BASE_RATE) so the probability is honest.
    odds = prob / (1 - prob) * BASE_RATE / (1 - BASE_RATE)
    prob = odds / (1 + odds)

    preprocess, clf = model.named_steps["preprocess"], model.named_steps["model"]
    z = preprocess.transform(row)
    z = (z.toarray() if hasattr(z, "toarray") else np.asarray(z))[0]
    names = [n.removeprefix("num__") for n in preprocess.get_feature_names_out()]
    contrib = pd.Series(z * clf.coef_[0], index=names)
    contrib = contrib[[c for c in DESCRIBE if c in profile]].sort_values(ascending=False)

    factors = [(col, DESCRIBE[col](profile[col]), float(c)) for col, c in contrib.items()]
    return {"probability": prob, "factors": factors}


def compare(p: float) -> str:
    """Describe a probability in words relative to BASE_RATE, so the language model does no arithmetic."""
    ratio = p / BASE_RATE
    if ratio >= 1.25:
        return f"higher than average (about {ratio:.1f} times as high)"
    if ratio > 0.8:
        return "about the same as average"
    return "lower than average"


def effect(c: float) -> str:
    """Describe one contribution (log-odds) in words: direction and rough size."""
    if abs(c) < MIN_EFFECT:
        return "barely matters"
    size = "a lot" if abs(c) >= 0.35 else "moderately" if abs(c) >= 0.15 else "a little"
    return f"{'raises' if c > 0 else 'lowers'} it {size}"


def explanation_prompt(result: dict) -> str:
    """Turn a prediction into a prompt with words, not codes."""
    p = result["probability"]
    ranked = sorted(result["factors"], key=lambda f: abs(f[2]), reverse=True)
    effects = "; ".join(f"{text} ({effect(c)})" for _, text, c in ranked)
    prompt = (f"The model gives this student a {p:.0%} probability of sleeping under 7 hours a night. "
              f"The average student in the data has {BASE_RATE:.0%}, so this is {compare(p)}. "
              "What each of the student's answers does to that probability, compared with an average "
              f"student in the data, biggest first: {effects}. "
              "Explain this simply to the student.")
    # Decided here, not left to the language model, so it is never forgotten.
    if any(FREQUENCY[1] in text for col, text, _ in result["factors"]
           if col in ("depression_frequency", "anxiety_frequency")):
        prompt += (" The student feels depressed or anxious daily, so end with one kind sentence "
                   f"that {HELP} can help.")
    return prompt


def explain(profile: dict) -> tuple[dict, str]:
    """Predict for one student and let the language model explain it in plain words."""
    result = predict(profile)
    return result, ask(explanation_prompt(result))
