"""Follow-up questions (agreed 16 Dec 2026).

A follow-up such as "What about master's?" or "When is it due?" says little
on its own, so searching for it finds the wrong chunks, even though the answer
prompt has the conversation. When the conversation has an earlier real question
AND the new one looks dependent on it, one LLM call rewrites it into a
standalone question ("How much is tuition for master's programs?"), and the
search uses that.

Only the search uses the rewrite. The chat, the database (so analytics) and the
answer prompt keep the visitor's own wording. If the rewrite fails for any
reason (busy, daily limit, empty or odd output), the original question is
searched, as before.
"""

import logging
import re

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from app.models import ChatMessage, MessageRole
from app.services.llm import LLM

logger = logging.getLogger(__name__)

# "Short": up to this many words. Longer questions usually stand on their own.
SHORT_QUESTION_WORDS = 5

# Words that point back to the conversation: "Is it open on Saturday?",
# "What about master's?", "How do I apply there?", "And for international students?"
DEPENDENT = re.compile(
    r"\b(?:it|its|that|this|they|them|their|there|those|these|he|she|him|her)\b"
    r"|\bwhat about\b|\bhow about\b|^and\b|^also\b",
    re.IGNORECASE,
)

# Each earlier answer is cut to this length in the rewrite prompt: the start is
# enough to tell what "it" means, and keeps the extra call small.
ANSWER_CHARS = 600
MAX_REWRITE_CHARS = 300

REWRITE_INSTRUCTION = """You rewrite a follow-up question so it can be understood without the conversation.
Use the conversation only to work out what the follow-up refers to (for example "it", "there", "what about").
Do not answer the question. Do not add any facts, names or numbers that the user did not ask about.
If the question already stands on its own, return it unchanged.
Reply with the rewritten question only, on one line."""


def looks_dependent(question: str) -> bool:
    """True if the question is short or refers back to the conversation."""
    return len(question.split()) <= SHORT_QUESTION_WORDS or bool(DEPENDENT.search(question))


def rewrite_question(llm: LLM, history: list[ChatMessage], question: str) -> str:
    """The question rewritten to stand on its own, or the original if that fails.
    `llm` is passed in by rag_service, so both of a turn's calls use the same model."""
    try:
        rewritten = _clean(llm.generate(build_rewrite_prompt(history, question)))
    except Exception as exc:  # the rewrite is optional: never let it fail the chat
        logger.warning("Follow-up rewrite failed (%s); searching the original question.", type(exc).__name__)
        return question
    if not rewritten:
        return question
    logger.info("Follow-up rewritten for search: %r -> %r", question, rewritten)
    return rewritten


def build_rewrite_prompt(history: list[ChatMessage], question: str) -> list[BaseMessage]:
    messages: list[BaseMessage] = [SystemMessage(REWRITE_INSTRUCTION)]
    for message in history:
        if message.role == MessageRole.user:
            messages.append(HumanMessage(message.content))
        else:
            messages.append(AIMessage(message.content[:ANSWER_CHARS]))
    messages.append(HumanMessage(f"Follow-up question to rewrite: {question}"))
    return messages


def _clean(text: str) -> str:
    """First line, without quotes or a label. Empty if unusable (too long, so
    probably an answer rather than a question)."""
    line = text.strip().splitlines()[0].strip() if text.strip() else ""
    line = re.sub(r"^(?:rewritten question|standalone question|question)\s*:\s*", "", line, flags=re.IGNORECASE)
    line = line.strip(" \"'“”")
    return line if len(line) <= MAX_REWRITE_CHARS else ""
