"""Messages answered without the embedding API or the LLM (agreed 16 Dec 2026),
so they cost nothing from the free-tier quotas:

- small talk (greetings, thanks, goodbyes): a short fixed reply and three
  suggested questions;
- questions about the assistant itself ("who are you", "is this accurate",
  "where does your information come from", "how up to date"): a reply built
  from real data in services/assistant_info.py;
- questions in Khmer: a fixed reply asking for English (KHMER_REPLY).

Detection is simple matching on the WHOLE message ("Hi!", "thank you so much",
"Who are you?"): a message such as "Hi, how much is tuition?" contains a real
question, so it goes through the normal pipeline.
"""

import random
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

Intent = Literal["greeting", "thanks", "goodbye"]

PHRASES: dict[Intent, set[str]] = {
    "greeting": {
        "hi", "hello", "hey", "hiya", "howdy", "greetings", "yo",
        "good morning", "good afternoon", "good evening",
        "សួស្តី", "ជំរាបសួរ",  # Khmer: hello
    },
    "thanks": {
        "thanks", "thank you", "thank u", "thx", "ty", "many thanks", "cheers",
        "appreciate it", "i appreciate it", "that helps", "that helped",
        "អរគុណ", "អរគុណច្រើន",  # Khmer: thank you (very much)
    },
    "goodbye": {
        "bye", "bye bye", "goodbye", "good bye", "see you", "see you later", "see ya",
        "good night", "take care", "have a nice day", "have a good day",
        "លាហើយ", "លាសិនហើយ",  # Khmer: goodbye
    },
}

# Words that may come before or after a phrase without changing it:
# "ok thanks", "great, thank you", "hello there", "thanks so much", "bye for now".
LEADING_WORDS = {"ok", "okay", "oh", "great", "cool", "nice", "perfect", "awesome", "alright", "well", "and"}
TRAILING_WORDS = {
    "there", "everyone", "all", "again", "so", "much", "very", "a", "lot",
    "for", "now", "the", "help", "assistant", "aupp", "bot", "friend",
}

# Longer messages are real questions, whatever words they contain.
MAX_WORDS = 8

REPLIES: dict[Intent, str] = {
    "greeting": (
        "Hello! I'm AUPP Assistant. I answer questions about the American University of Phnom Penh "
        "from its official web pages and documents. What would you like to know?"
    ),
    "thanks": "You're welcome! Is there anything else you'd like to know about AUPP?",
    "goodbye": "Goodbye, and good luck! Come back any time you have a question about AUPP.",
}

# The same six questions as the website's start screen
# (frontend/src/components/SuggestedQuestions.tsx): keep the two lists in step.
# Also offered under refusals (rag_service.suggestions_for()).
SUGGESTED_QUESTIONS = [
    "What are the bachelor's admission steps?",
    "How much is tuition per year?",
    "What scholarships does AUPP offer?",
    "When does the next semester start?",
    "Can international students apply?",
    "What programs does AUPP offer?",
]
SUGGESTIONS_SHOWN = 3


@dataclass(frozen=True)
class SmallTalk:
    intent: Intent
    reply: str
    suggestions: list[str]


def detect_small_talk(message: str) -> SmallTalk | None:
    """The small-talk reply for this message, or None if it needs a real answer."""
    intent = small_talk_intent(message)
    if intent is None:
        return None
    return SmallTalk(
        intent=intent,
        reply=REPLIES[intent],
        suggestions=pick_suggestions(),
    )


def pick_suggestions() -> list[str]:
    """Three different questions from SUGGESTED_QUESTIONS, in random order."""
    return random.sample(SUGGESTED_QUESTIONS, SUGGESTIONS_SHOWN)


def small_talk_intent(message: str) -> Intent | None:
    """"greeting", "thanks" or "goodbye" if the whole message is small talk, else None."""
    words = _normalise(message).split()
    if not words or len(words) > MAX_WORDS:
        return None
    while len(words) > 1 and words[0] in LEADING_WORDS:
        words = words[1:]
    while len(words) > 1 and words[-1] in TRAILING_WORDS:
        words = words[:-1]
    phrase = " ".join(words)
    for intent, phrases in PHRASES.items():
        if phrase in phrases:
            return intent
    return None


# ---------- Questions about the assistant ----------

AboutTopic = Literal["about", "accuracy", "sources", "freshness"]

_INFO = r"(?:information|info|data|answers?|knowledge)"
_YOU = rf"(?:you|this|it|this bot|this chatbot|this assistant|your {_INFO}|the {_INFO}|this {_INFO})"

# Each pattern must match the whole normalised message (see about_topic()).
ABOUT_PATTERNS: dict[AboutTopic, list[str]] = {
    # Who or what the assistant is, and what it can do.
    "about": [
        r"(?:who|what) are you",
        r"who (?:made|built|created|developed) (?:you|this(?: bot| chatbot| assistant)?)",
        r"what is (?:this(?: bot| chatbot| assistant)?|aupp assistant)",
        r"are you (?:a |an )?(?:bot|chatbot|robot|ai|human|real person|person|chatgpt|gemini)",
        r"introduce yourself",
        r"tell me about (?:yourself|you)",
        r"what can you (?:do|help(?: me)? with|answer)",
        r"what (?:do|can) you know",
        r"how can you help(?: me)?",
        r"what (?:questions|things|topics) can i ask(?: you)?(?: about)?",
        r"what do you do",
        r"help",
    ],
    "accuracy": [
        rf"(?:is|are) {_YOU} (?:accurate|reliable|correct|trustworthy|right|true|always right)",
        rf"how (?:accurate|reliable|trustworthy|correct|good) (?:is|are) {_YOU}",
        rf"can i (?:trust|rely on|believe) (?:{_YOU}|your answers?)",
        r"do you (?:ever )?(?:make mistakes|get things wrong|hallucinate)",
        r"are you ever wrong",
        r"what is your accuracy",
    ],
    "sources": [
        rf"where (?:does|do) (?:your|this|the) {_INFO} come from",
        rf"where (?:do|did) you get (?:your|this|the|that) {_INFO}(?: from)?",
        rf"where (?:is|are) (?:your|this|the) {_INFO} from",
        r"what (?:are|is) your (?:sources?|data|knowledge)",
        r"what (?:sources|information|data|documents) do you use",
        r"what are you (?:trained|based) on",
    ],
    "freshness": [
        rf"how (?:up to date|current|recent) (?:is|are) {_YOU}",
        # Not "how old is it?": after a question about AUPP, that asks AUPP's age.
        rf"how old (?:is|are) (?:your|the|this) {_INFO}",
        rf"(?:is|are) {_YOU} (?:up to date|current|recent|outdated|out of date)",
        rf"when (?:were you|was {_YOU}) (?:last )?(?:updated|trained|indexed|refreshed)",
        rf"when did you last update(?: your {_INFO})?",
        rf"how often (?:are you|(?:is|are) {_YOU}) updated",
    ],
}
_COMPILED_ABOUT = {
    topic: [re.compile(pattern) for pattern in patterns] for topic, patterns in ABOUT_PATTERNS.items()
}

# Words that may come before or after the question: "hi, who are you?",
# "so is this accurate?", "what can you do please".
ABOUT_LEADING_WORDS = {"hi", "hello", "hey", "ok", "okay", "so", "but", "and", "well", "um"}
ABOUT_TRAILING_WORDS = {"please", "exactly", "anyway", "then", "actually"}
ABOUT_MAX_WORDS = 14

CONTRACTIONS = {
    "what's": "what is", "who's": "who is", "where's": "where is",
    "how's": "how is", "it's": "it is", "that's": "that is",
}


def about_topic(message: str) -> AboutTopic | None:
    """The topic, if the whole message asks about the assistant itself, else None."""
    words = [CONTRACTIONS.get(word, word) for word in _normalise(message).split()]
    if not words or len(words) > ABOUT_MAX_WORDS:
        return None
    while len(words) > 1 and words[0] in ABOUT_LEADING_WORDS:
        words = words[1:]
    while len(words) > 1 and words[-1] in ABOUT_TRAILING_WORDS:
        words = words[:-1]
    text = " ".join(words)
    for topic, patterns in _COMPILED_ABOUT.items():
        if any(pattern.fullmatch(text) for pattern in patterns):
            return topic
    return None


# ---------- Broad overview questions ----------

_AUPP = r"(?:aupp|the university|this university|(?:the )?american university of phnom penh)"

# "Tell me about AUPP", "What is AUPP?", "overview", "everything about AUPP".
# Answered from fixed topic searches (services/overview.py), not from a search
# for the question itself: a broad question finds pages that are only loosely
# about everything (student life, the library) instead of programs or tuition.
OVERVIEW_PATTERNS = [
    rf"(?:(?:can|could) you )?(?:tell|teach) me (?:all |everything )?about {_AUPP}",
    rf"what is {_AUPP}(?: about| like)?",
    rf"(?:give me |i want |i would like )?(?:an? )?(?:quick |short |brief |general )?"
    rf"(?:overview|summary|introduction)(?: (?:of|about|on) {_AUPP})?",
    rf"{_AUPP} (?:overview|summary|introduction|info|information)",
    rf"(?:everything|all|info|information) (?:about|on) {_AUPP}",
    rf"(?:introduce|describe|explain) {_AUPP}",
    rf"what (?:do you know|can you tell me) about {_AUPP}",
    r"aupp",
]
_COMPILED_OVERVIEW = [re.compile(pattern) for pattern in OVERVIEW_PATTERNS]
OVERVIEW_LEADING_WORDS = {"hi", "hello", "hey", "ok", "okay", "so", "please", "well"}
OVERVIEW_TRAILING_WORDS = {"please", "briefly"}


def is_overview_request(message: str) -> bool:
    """True if the whole message asks for a general overview of AUPP."""
    words = [CONTRACTIONS.get(word, word) for word in _normalise(message).split()]
    if not words or len(words) > ABOUT_MAX_WORDS:
        return False
    while len(words) > 1 and words[0] in OVERVIEW_LEADING_WORDS:
        words = words[1:]
    while len(words) > 1 and words[-1] in OVERVIEW_TRAILING_WORDS:
        words = words[:-1]
    text = " ".join(words)
    return any(pattern.fullmatch(text) for pattern in _COMPILED_OVERVIEW)


# ---------- Questions in Khmer ----------

# The assistant answers in English only (brief), so a Khmer question gets this
# fixed reply instead of whatever the LLM decides (agreed 23 Dec 2026: the same
# question was answered in Khmer one day and called off-topic the next).
KHMER_REPLY = (
    "សូមអភ័យទោស ខ្ញុំអាចឆ្លើយបានតែជាភាសាអង់គ្លេសប៉ុណ្ណោះ។ "
    "សូមសួរសំណួររបស់អ្នកជាភាសាអង់គ្លេស ឬជ្រើសរើសសំណួរមួយខាងក្រោម។\n\n"
    "Sorry, I can only answer in English. Please ask your question in English, "
    "or try one of these questions:"
)


def is_khmer(message: str) -> bool:
    """True if the message has more Khmer than Latin letters, so a Khmer question
    naming "AUPP" counts, and an English one quoting a Khmer word doesn't."""
    khmer = len(re.findall(r"[\u1780-\u17b3]", message))
    latin = len(re.findall(r"[A-Za-z]", message))
    return khmer > latin


def answered_without_llm(message: str) -> bool:
    """True for small talk, questions about the assistant and Khmer questions: none
    counts as an earlier real question (so the next one can still use the answer cache)."""
    return small_talk_intent(message) is not None or about_topic(message) is not None or is_khmer(message)


def _normalise(text: str) -> str:
    """Lower case, curly apostrophes straightened, punctuation and emoji removed.

    Letters (L), combining marks (M: Khmer vowel signs are marks) and digits (N)
    are kept, so Khmer words survive. Invisible format characters (Cf, such as
    the zero-width space often typed between Khmer words) are dropped;
    everything else becomes a space.
    """
    text = text.lower().replace("’", "'")
    kept = [
        char if unicodedata.category(char)[0] in "LMN" or char == "'"
        else "" if unicodedata.category(char) == "Cf"
        else " "
        for char in text
    ]
    return " ".join("".join(kept).split())
