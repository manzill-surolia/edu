"""
A conversation in which Claude can ask you: the tool AskUserQuestion.

The conversation of commands/run_a_command.py, with one more tool.
  - In Claude Code the questions come as a list to choose from,
    with "Other" for an answer in your own words.
  - Here the answers are always in somebody's own words.
  - Every conversation of refine/ has the tool, as in Claude Code.
    Only one of them asks for questions first.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from claude_code.tools import TOOLS
from commands.run_a_command import Conversation, user, work

ASK = {
    "name": "AskUserQuestion",
    "description": "Ask the user one to four questions at once. Use it when the answer changes what you build and is not in the code.",
    "input_schema": {"type": "object", "required": ["questions"], "additionalProperties": False, "properties": {"questions": {
        "type": "array", "items": {
            "type": "object", "required": ["question", "header", "options", "multiSelect"], "additionalProperties": False, "properties": {
                "question": {"type": "string", "description": "The whole question"},
                "header": {"type": "string", "description": "One word for it, at most 12 characters"},
                "options": {"type": "array", "description": "Two to four possible answers", "items": {
                    "type": "object", "required": ["description", "label"], "additionalProperties": False,
                    "properties": {"description": {"type": "string"}, "label": {"type": "string"}}}},
                "multiSelect": {"type": "boolean"}}}}}},
}
MAX_IN_TEXT = 3  # so often the program answers questions that come without the tool
ASK_FIRST = ("Don't write any code yet. First ask me, with AskUserQuestion, what you have to know and can't see in the code: how the data "
             "changes, how it is used, what happens when it is wrong. Write the file when you have my answers.")

# Names for the types below, from the inside out.
# One question with its answer, such as ("How old may the number be?", "On a book page, 10 minutes.").
QuestionAndAnswer = tuple[str, str]

# Every question that was asked, each with its answer, in order.
QuestionsAndAnswers = list[QuestionAndAnswer]


@dataclass
class Talk(Conversation):
    """`answer` stands for the person at the keyboard: it gets one question and returns what that person says."""
    client: object = None
    answer: Callable[[str], str] = lambda question: "I don't know. Choose, and tell me what you chose."
    asked: QuestionsAndAnswers = field(default_factory=list)  # every question with its answer
    at_first_question: dict[str, str] | None = None  # the files at that moment

    def say(self, text: str) -> str:
        self.messages.append(user(text))
        return work(self.client, self, self.messages, None, [*TOOLS, ASK])

    def use(self, block, command, tools) -> tuple[str, bool]:
        if block.name != ASK["name"]:
            return super().use(block, command, tools)
        questions = block.input.get("questions") if isinstance(block.input, dict) else None
        texts = [q.get("question") if isinstance(q, dict) else None for q in questions] if isinstance(questions, list) else []
        if not texts or not all(isinstance(text, str) and text.strip() for text in texts):
            return "AskUserQuestion needs questions, each with a text.", True
        if not self.asked:
            self.at_first_question = dict(self.files)
        new = [(text, self.answer(text)) for text in texts]
        self.asked += new
        return "\n".join(f"Question: {question}\nAnswer: {answer}" for question, answer in new), False


#   Good practice: ask the model to put its questions to you before it writes any file, where the code doesn't explain the area, because it can't know what you never wrote down.

#   Bad practice: asking the model to build at once: it fills the gaps with guesses, such as how old a cached number may be, and you find out from a second version.

# ask_first(): has the model ask its questions before it writes any code.
#   def ask_first(...)  makes a function with this name
#   talk: Talk          input: the conversation, with the tool for questions
#   request: str        input: what to build, in words
#   path: str           input: the file that the model has to write
#   -> str              returns what the model said last
def ask_first(talk: Talk, request: str, path: str) -> str:
    # Step 7:

    # talk.say() sends the request with ASK_FIRST added below it, and gives back what the model says once its turn is over.
    #   f"...\n\n..."  one text: the request, an empty line, ASK_FIRST
    #   {ASK_FIRST}    "Don't write any code yet. First ask me, ..."
    #   talk.say(...)  sends it; Talk.use() answers the tool's questions
    #   said = ...     keeps the model's last words
    said = talk.say(f"{request}\n\n{ASK_FIRST}")

    # The model can also ask in plain text, without the tool: up to MAX_IN_TEXT (3) times, the program answers that too.
    #   for _ in range(...)  runs the lines below again; _ is never read
    #   range(MAX_IN_TEXT)   three rounds at most
    for _ in range(MAX_IN_TEXT):
        # The loop ends (break) once the file is written (path is in talk.files), or when the model stopped early.
        if path in talk.files or said.startswith("[stopped"):
            break

        # We keep the model's question together with the person's answer in talk.asked.
        #   talk.answer(said)       the person's answer; in the run, Kofi's
        #   (said, ...)             a tuple: the question and its answer
        #   talk.asked.append(...)  adds the pair at the end of the list
        talk.asked.append((said, talk.answer(said)))

        # The answer goes back to the model as the next message, and said gets what the model says to it.
        #   talk.asked[-1]  the last pair in the list
        #   [1]             its second part: the answer
        #   talk.say(...)   sends it, and gives back the model's words
        said = talk.say(talk.asked[-1][1])

    # We return what the model said last.
    return said
