"""Messages answered without the embedding API or the LLM (agreed 16 Dec 2026),
so they cost nothing from the free-tier quotas:

- small talk (greetings, thanks, goodbyes): a short fixed reply and three
  suggested questions;
- questions about the assistant itself ("who are you", "is this accurate",
  "where does your information come from", "how up to date"): a reply built
  from real data in services/assistant_info.py;
- everyday questions ("what day is it", "how are you", "tell me a joke"): a
  short fixed reply and three suggested questions; since 31 Dec 2026 also banter
  ("bruh", "what do you mean", "are you gay", "you are stupid");
- messages from someone in distress: services/wellbeing.py;
- questions in Khmer: a fixed reply asking for English (KHMER_REPLY).

Detection is simple matching on the WHOLE message ("Hi!", "thank you so much",
"Who are you?"): a message such as "Hi, how much is tuition?" contains a real
question, so it goes through the normal pipeline.
"""

import random
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from app.services.dates import now_in_cambodia
from app.services.wellbeing import is_distress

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
        r"what is your name",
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


# ---------- Everyday questions ----------

# Agreed 28 Dec 2026: "What day is it today?" was answered one day and called
# off-topic another, because the LLM decided. Simple everyday messages now get a
# fixed reply. Weather, sums and general knowledge are still declined.
EverydayTopic = Literal[
    "today", "tomorrow", "yesterday", "time", "how_are_you", "meeting", "help", "joke", "compliment",
    "acknowledge", "reaction", "confused", "nonsense", "personal", "dating", "insult", "bored",
]

_TODAY = r"(?:today|now|right now|currently)"
_PRAISE = r"(?:good|great|nice|cool|smart|clever|awesome|amazing|helpful|useful|the best|wonderful|excellent|kind)"

_I_AM = r"(?:i am|i'm|im)"
_YOU_ARE = r"(?:you are|you're|ur|u r|you|this(?: bot| chatbot| assistant)?(?: is)?)"
_INSULT = r"(?:stupid|dumb|useless|bad|terrible|trash|garbage|annoying|an? idiot|idiot|the worst|not (?:helpful|smart|useful))"
_PARTNER = r"(?:gf|bf|girlfriend|boyfriend|girl friend|boy friend|date|wife|husband|partner)"

# Each pattern must match the whole message (see everyday_topic()).
EVERYDAY_PATTERNS: dict[EverydayTopic, list[str]] = {
    "today": [
        rf"(?:what|which) (?:day|date|month|year)(?: of the week)? (?:is it|it is|is today|today is|is this)(?: {_TODAY})?",
        rf"(?:what|which) (?:day|date) {_TODAY}",
        rf"what is the (?:day|date|day and date|date and day) {_TODAY}",
        r"what is (?:today|the current date)",
        r"(?:what is )?(?:today's|todays) (?:day|date)",
    ],
    "tomorrow": [
        r"(?:what|which) (?:day|date) (?:is|will)(?: it)?(?: be)? tomorrow(?: be)?",
        r"what is (?:tomorrow|tomorrow's (?:day|date))",
    ],
    "yesterday": [
        r"(?:what|which) (?:day|date) (?:was|is)(?: it)? yesterday",
        r"what (?:was|is) (?:yesterday|yesterday's (?:day|date))",
    ],
    "time": [
        rf"what time (?:is it|it is)(?: {_TODAY})?(?: in (?:cambodia|phnom penh))?",
        rf"what is the time {_TODAY}",
        r"(?:what is the )?current time",
    ],
    "how_are_you": [
        r"how are you(?: doing| feeling)?(?: today| now)?",
        r"how (?:is it going|is your day|do you do)",
        r"are you (?:ok|okay|fine|well|good)",
    ],
    "meeting": [r"(?:it is )?(?:nice|good|great|pleased) to meet you"],
    "help": [
        r"(?:can|could|will|would) you (?:please )?(?:help|assist)(?: me)?",
        r"(?:i need|i want) (?:some |your )?help",
        r"(?:please )?help me",
        r"(?:can|may|could) i ask (?:you )?(?:a question|something|some questions)",
    ],
    "joke": [
        r"(?:(?:can|could) you )?(?:please )?tell (?:me )?(?:a|another) (?:funny )?joke",
        r"(?:do you know|say) (?:a|any) (?:funny )?jokes?",
        r"make me laugh",
    ],
    "compliment": [
        rf"(?:you are|you're|this is) (?:so |very |really )?(?:a )?{_PRAISE}(?: (?:bot|chatbot|assistant))?",
        r"(?:good|great|nice|excellent) (?:job|work|bot)",
        r"well done",
        r"i (?:like|love) (?:you|this|this (?:bot|chatbot|assistant))",
    ],
    # Agreed 31 Dec 2026: banter got "I could not find a reliable answer", after up to three
    # LLM calls. Not "yes" or "really?": they may answer or question the last reply.
    "acknowledge": [r"(?:ok|okay|k|cool|nice|alright|got it|i see|no|nope|nah|(?:a?ha){2,}h?|(?:he){2,}|lo+l|lmao|wow)"],
    "reaction": [r"(?:bru+h+|bro|omg|oh my god|wtf|smh|come on|seriously|ugh+|not helpful|that (?:is not|didn't|did not) help(?:ful)?)"],
    "nonsense": [r"(?:test|testing|test test|hello world|(?:asdf|qwer|zxcv)\w*|bla(?: ?bla)+)"],
    "personal": [
        r"are you (?:a |an )?(?:gay|straight|lesbian|bi|bisexual|trans|single|married|male|female|boy|girl|man|woman|boy or (?:a )?girl)",
        r"do you (?:love|like|hate|miss) me",
        rf"do you have (?:an? |any )?(?:{_PARTNER}|feelings|emotions|family|friends|gender)",
        rf"will you (?:marry me|be my {_PARTNER}|date me|go out with me)",
        r"how old are you|what is your (?:age|gender|sexuality)|where do you live",
    ],
    "dating": [
        rf"(?:(?:can|could) you )?(?:please )?(?:get|find|give) me (?:a |an )?{_PARTNER}(?: (?:at|in|from) (?:aupp|school|the school|university|campus|class))?",
        rf"(?:how (?:can|do) i|can i) (?:get|find) (?:a )?{_PARTNER}(?: (?:at|in|from) (?:aupp|school|the school|university|campus|class))?",
        rf"i (?:want|need) (?:a )?{_PARTNER}",
    ],
    "insult": [
        rf"{_YOU_ARE} (?:are |is )?(?:so |very |really |such )?{_INSULT}(?: (?:bot|chatbot|assistant))?",
        r"(?:you|this(?: bot)?) sucks?|shut up|(?:stupid|dumb|useless|bad) (?:bot|chatbot|ai|assistant)|i hate (?:you|this(?: bot)?)",
    ],
    "bored": [rf"{_I_AM} (?:so |very |really )?bored", r"(?:i have )?nothing to do", r"entertain me"],
}
# These may also ask for the date or time of something mentioned earlier
# ("When is orientation?", "What is the date?"), so they only count as
# everyday questions before the first real question.
EVERYDAY_FIRST_PATTERNS: dict[EverydayTopic, list[str]] = {
    "today": [r"what is the (?:day|date)"],
    "time": [r"what is the time"],
}

# What may come before or after: "Hi, can you tell me what day it is please?"
_EVERYDAY_BEFORE = (
    r"(?:(?:hi|hello|hey|ok|okay|so|and|but|well|please|good (?:morning|afternoon|evening)) )*"
    r"(?:(?:(?:can|could|would) you (?:please )?)?tell me |do you know )?"
)
_EVERYDAY_AFTER = r"(?: (?:please|there|assistant|then))*"

# After a real answer these ask to explain it, so they go through the normal pipeline.
CONFUSED = re.compile(
    r"(?:(?:sorry|but|wait) )?(?:hu+h|what|what do you mean|what does (?:that|this) mean"
    r"|(?:i )?(?:don't|dont|do not) (?:understand|get it)|i am confused|i'm confused|im confused)"
)


def _compile_everyday(patterns: dict[EverydayTopic, list[str]]) -> dict[EverydayTopic, re.Pattern[str]]:
    return {
        topic: re.compile(f"{_EVERYDAY_BEFORE}(?:{'|'.join(options)}){_EVERYDAY_AFTER}")
        for topic, options in patterns.items()
    }


_COMPILED_EVERYDAY = _compile_everyday(EVERYDAY_PATTERNS)
_COMPILED_EVERYDAY_FIRST = _compile_everyday(EVERYDAY_FIRST_PATTERNS)

# The date and time replies are written in everyday_reply().
EVERYDAY_REPLIES: dict[EverydayTopic, str] = {
    "how_are_you": "I'm doing well, thank you for asking! What would you like to know about AUPP?",
    "meeting": "Nice to meet you too! What would you like to know about AUPP?",
    "help": "Of course! Ask me anything about AUPP, such as admissions, programs, tuition or scholarships.",
    "joke": (
        "Why did the student eat their homework? Because the teacher said it was a piece of cake!\n\n"
        "Is there anything you'd like to know about AUPP?"
    ),
    "compliment": "Thank you, that's kind of you! Is there anything else you'd like to know about AUPP?",
    "acknowledge": "Alright! I'm here whenever you have a question about AUPP.",
    "reaction": (
        "Sorry if that wasn't what you were looking for! Try asking in a different way, "
        "or pick one of these questions:"
    ),
    "confused": (
        "Sorry, let me be clearer. I look for answers in AUPP's official pages and documents, so I can help with "
        "things like admissions, programs, tuition, scholarships, student rules and campus life. "
        "Try asking with a few more details, or pick one of these questions:"
    ),
    "nonsense": "I'm here and working! Ask me anything about AUPP, or pick one of these questions:",
    "personal": (
        "I'm a chatbot, so I don't have an age, a gender, feelings or a love life. "
        "But I'm always happy to talk about AUPP! What would you like to know?"
    ),
    "dating": (
        "Finding you a date is beyond my skills! Student clubs and events are a good way to meet people, though: "
        "ask me \"What clubs can I join?\""
    ),
    "insult": "I'm sorry I wasn't more helpful. Tell me what you're looking for at AUPP, and I'll try again.",
    "bored": (
        "Then let's explore! Ask me about AUPP's clubs and sports, studying in the U.S. with a dual degree, "
        "or pick one of these questions:"
    ),
}


def everyday_topic(message: str, after_question: bool = False, after_answer: bool = False) -> EverydayTopic | None:
    """The topic, if the whole message is an everyday question, else None.
    after_question: the conversation already has a real question (see EVERYDAY_FIRST_PATTERNS).
    after_answer: the last reply was a real answer, not a refusal (see CONFUSED)."""
    text = " ".join(CONTRACTIONS.get(word, word) for word in _normalise(message).split())
    if not text and message.strip():
        return "nonsense"  # only punctuation or emoji
    if CONFUSED.fullmatch(text):
        return None if after_answer else "confused"
    for compiled in [_COMPILED_EVERYDAY] if after_question else [_COMPILED_EVERYDAY, _COMPILED_EVERYDAY_FIRST]:
        for topic, pattern in compiled.items():
            if pattern.fullmatch(text):
                return topic
    return None


def everyday_reply(topic: EverydayTopic, now: datetime | None = None) -> str:
    """The fixed reply. Dates and the time come from the server's clock, in Cambodian time."""
    now = now or now_in_cambodia()

    def day(moment: datetime) -> str:
        return f"{moment:%A}, {moment.day} {moment:%B %Y}"

    more = "Is there anything you'd like to know about AUPP?"
    if topic == "today":
        return f"Today is {day(now)} (Cambodia time). {more}"
    if topic == "tomorrow":
        return f"Tomorrow is {day(now + timedelta(days=1))} (Cambodia time). {more}"
    if topic == "yesterday":
        return f"Yesterday was {day(now - timedelta(days=1))} (Cambodia time). {more}"
    if topic == "time":
        clock = f"{now:%I:%M %p}".lstrip("0")
        return f"It's {clock} in Cambodia, on {day(now)}. {more}"
    return EVERYDAY_REPLIES[topic]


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
    """True for small talk, everyday questions, questions about the assistant and Khmer questions:
    none counts as an earlier real question (so the next one can still use the answer cache)."""
    return (
        small_talk_intent(message) is not None
        or about_topic(message) is not None
        or everyday_topic(message) is not None
        or is_khmer(message)
        or is_distress(message)
    )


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
