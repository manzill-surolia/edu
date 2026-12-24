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


@dataclass
class Talk(Conversation):
    """`answer` stands for the person at the keyboard: it gets one question and returns what that person says."""
    client: object = None
    answer: Callable[[str], str] = lambda question: "I don't know. Choose, and tell me what you chose."
    asked: list[tuple[str, str]] = field(default_factory=list)  # every question with its answer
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


def ask_first(talk: Talk, request: str, path: str) -> str:
    # Step 7: Use the interview pattern: let Claude ask its questions before it builds the stock cache.
    #
    #   Kofi wants a cache for the number of copies, and Claude can't see in the code how that number behaves. Kofi knows things he never wrote down: the warehouse tells the webhook about every 5 minutes, and a payment may see a number at most 30 seconds old. In unfamiliar domains like this, questions surface considerations the developer may not have anticipated, such as cache invalidation strategies, before any file is written.
    #
    #   Good practice: ask Claude to put its questions to you before it writes any file, where the code doesn't explain the area, because it can't know what you never wrote down.
    #   Bad practice: asking Claude to build at once: it fills the gaps with guesses, such as how old a cached number may be, and you find out from a second version.
    #
    #   So the request says to ask first and to write the file only after the answers, an answer costing one line now instead of a second version later: ask_first(talk, request, path) sends it and answers each question.
    # talk.say(text) sends the request with ASK_FIRST; Talk.use() answers each AskUserQuestion call with talk.answer, and the design considerations come back as answers.
    said = talk.say(f"{request}\n\n{ASK_FIRST}")
    # Claude can also ask in plain text, without the tool: up to MAX_IN_TEXT (3) times, the program answers that too.
    for _ in range(MAX_IN_TEXT):
        # The loop ends once the file is written, or when Claude stopped early.
        if path in talk.files or said.startswith("[stopped"):
            break
        # talk.answer(said) is what Kofi says, and it goes back to Claude as the next message.
        talk.asked.append((said, talk.answer(said)))
        said = talk.say(talk.asked[-1][1])
    return said
