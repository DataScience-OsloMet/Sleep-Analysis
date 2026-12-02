"""Interface for the agent: fill in a student, get a prediction and an explanation, ask follow-ups.

Run it from the project folder:  uv run python -m src.app
or from 04_agent.ipynb with  build_app().launch()
"""

import gradio as gr

from src.agent import (ACTIVITY, BASE_RATE, FOOD, FREQUENCY, KIDS, MIN_EFFECT, SEX, SYSTEM,
                       Dialog, explanation_prompt, predict)

DISCLAIMER = (
    "The model is trained on a US health survey (NHIS 2024, 1 085 students). "
    "It shows what tends to go together with short sleep, not what causes it, "
    "and it is not medical advice."
)

FOLLOW_UP = (
    "\n\nIf the student asks what would happen if something changed, do not guess a number:"
    " tell them to change it in the form on the left and press Predict again."
)


# Gradio dropdowns take (label, value) pairs, so the user sees words and the model gets codes.
def _choices(codes: dict) -> list[tuple[str, int]]:
    return [(label.capitalize(), code) for code, label in codes.items()]


def run_prediction(age, sex, hours, depression, anxiety, activity, food, kids):
    profile = {
        "age": age, "sex": sex, "weekly_work_hours": hours,
        "depression_frequency": depression, "anxiety_frequency": anxiety,
        "activity_guideline_status": activity, "food_security": food, "kids_household": kids,
    }
    result = predict(profile)
    prompt = explanation_prompt(result)

    # The prediction starts a new dialog, so follow-up questions know what it was about.
    dialog = Dialog(SYSTEM + FOLLOW_UP)
    explanation = dialog.say(prompt)

    prob = result["probability"]
    factors = "\n".join(
        f"- {'↑' if c > 0 else '↓'} {text}" for _, text, c in result["factors"] if abs(c) > MIN_EFFECT
    )
    summary = f"## {prob:.0%} chance of sleeping under 7 hours\n\nThe average student in the data: {BASE_RATE:.0%}\n\n**What moves it, compared with an average student in the data**\n\n{factors}"
    chat = [{"role": "assistant", "content": explanation}]
    return summary, chat, dialog


def follow_up(question, chat, dialog):
    if not question.strip():
        return "", chat
    if dialog is None:
        return "", chat + [{"role": "user", "content": question},
                           {"role": "assistant", "content": "Make a prediction first."}]
    answer = dialog.say(question)
    return "", chat + [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


def build_app() -> gr.Blocks:
    with gr.Blocks(title="Sleep-Analysis") as app:
        gr.Markdown("# Will this student sleep too little?\n" + DISCLAIMER)
        dialog = gr.State(None)

        with gr.Row():
            with gr.Column(scale=1):
                age = gr.Slider(18, 29, value=22, step=1, label="Age")
                sex = gr.Radio(_choices(SEX), value=2, label="Sex")
                hours = gr.Slider(0, 60, value=16, step=1, label="Weekly work hours")  # little data above 60
                depression = gr.Dropdown(_choices(FREQUENCY), value=4, label="How often depressed")
                anxiety = gr.Dropdown(_choices(FREQUENCY), value=4, label="How often worried, nervous or anxious")
                activity = gr.Dropdown(_choices(ACTIVITY), value=3, label="Physical activity")
                food = gr.Dropdown(_choices(FOOD), value=1, label="Food security")
                kids = gr.Dropdown(_choices(KIDS), value=0, label="Children in the family")
                button = gr.Button("Predict", variant="primary")

            with gr.Column(scale=2):
                summary = gr.Markdown("Fill in the student and press **Predict**.")
                chat = gr.Chatbot(label="Explanation", height=380)
                question = gr.Textbox(placeholder="Ask a follow-up question, e.g. «Does working cause this?»",
                                      show_label=False)

        inputs = [age, sex, hours, depression, anxiety, activity, food, kids]
        button.click(run_prediction, inputs, [summary, chat, dialog])
        question.submit(follow_up, [question, chat, dialog], [question, chat])
    return app


if __name__ == "__main__":
    build_app().launch()
