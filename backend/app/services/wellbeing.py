"""A caring fixed reply when a visitor writes that they are in distress (31 Dec 2026).

"I feel really depressed and want to give up" got "I could not find a reliable
answer". Checked before anything else and written by the server: no embedding and
no LLM, so it is always the same and works when the daily quota is used up.

Unlike small talk, the words may be anywhere in the message. A message caught by
mistake gets a kind reply; a missed one could matter much more.
"""

import re

from app.seed_sources import SEED_SOURCES

STUDENT_LIFE_URL = next(source.url for source in SEED_SOURCES if source.title == "Student Life")

_WANT = r"(?:want|wanna|going|gonna|plan|planning|thinking|think|thought|thoughts|feel like|wish|ready)"
_MYSELF = r"(?:myself|my self)"
_FEELING = r"(?:depressed|hopeless|worthless|suicidal|empty inside|like a burden)"
_NOT = r"(?:don't|dont|do not|can't|cant|cannot)"

DISTRESS = re.compile(
    "|".join(
        [
            rf"\b(?:kill|killing) {_MYSELF}\b",
            r"\b(?:end|ending|take|taking) my (?:own )?life\b",
            r"\b(?:commit|committing) suicide\b|\bsuicidal\b",
            rf"\b(?:hurt|hurting|harm|harming|cut|cutting) {_MYSELF} on purpose\b",
            rf"\b(?:{_WANT}|keep|started) (?:to |of |about )?(?:hurt|hurting|harm|harming|cutting) {_MYSELF}\b",
            rf"\b{_WANT} (?:to |of |about |i (?:was|were) )?(?:die|dying|dead)\b",
            rf"\b{_WANT} to end it all\b",
            rf"\b{_NOT} want to (?:live|be alive|exist)(?: any ?more)?$",
            rf"\b{_NOT} (?:want to )?(?:live|go on|take it) any ?more\b",
            r"\bno (?:reason|point) (?:to live|in living)\b|\bbetter off (?:dead|without me)\b",
            rf"\bi(?:'m| am|m)?(?: \w+){{0,3}} {_FEELING}\b",
            r"\bi(?:'ve| have) (?:\w+ )?depression\b",
            r"\bgive up on (?:life|everything|myself)\b",
            # Khmer: want to die, kill myself, suicide.
            "ចង់ស្លាប់|សម្លាប់ខ្លួន|អត្តឃាត",
        ]
    )
)

# The emergency numbers were checked on 31 Dec 2026 (Ministry of Tourism, UK and
# Australian travel advice). The counselling services are named on AUPP's Student Life page.
WELLBEING_REPLY = f"""I'm really sorry you're feeling this way. You don't have to deal with it alone.

I'm only a chatbot, so please talk to a person you trust today: a family member, a friend or a teacher.

- **If you might hurt yourself or are in danger**, go to the nearest hospital, or call **119** (ambulance) or **117** (police) in Cambodia.
- **To talk to someone trained to listen**, see the [helplines in Cambodia](https://findahelpline.com/countries/kh).
- **At AUPP**, the Student Affairs team offers [counseling and wellness programs]({STUDENT_LIFE_URL}).

If studying is part of what is hard right now, I can also help you find information about that."""


def is_distress(message: str) -> bool:
    """True if the visitor writes that they feel hopeless or may hurt themselves."""
    text = message.lower().replace("’", "'").replace("\u200b", "")
    text = " ".join(re.sub(r"[^\w\s'\u1780-\u17ff]", " ", text).split())
    return bool(DISTRESS.search(text))
