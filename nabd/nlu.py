"""
Natural language understanding.

Lightweight replacement for Snips NLU (which no longer installs on recent
Python versions). Speech recognition is constrained by the Nabaztag grammar
(asr/nabaztag-grammar-*.jsgf), so decoded sentences are short and close to
the example utterances of each service (*/nlu/intent_*.yaml). Each sentence
is compared to these utterances word by word; the closest one gives the
intent, provided it is close enough.

Slots:
- date: the day the request is about, formatted like Snips did
  ("YYYY-MM-DD 00:00:00 +00:00"). Services only use the date part.
- firstname: a value of the nabaztag/firstname entity.
"""

import datetime
import difflib
import math
import re
import traceback
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

from nabweb import settings

# Placeholders for slots in utterances.
DATE = "<date>"
FIRSTNAME = "<firstname>"

# [slot:entity](example value)
SLOT_RE = re.compile(
    r"\[(?P<slot>[^:\]]+):(?P<entity>[^\]]+)\]\((?P<value>[^)]*)\)"
)


class Language:
    """
    Language specific words: fillers to ignore, noise, contractions and date
    expressions (number of days from today), longest first.
    """

    def __init__(self, fillers, noise, contractions, dates):
        self.fillers = set(fillers)
        # Words that do not mean anything when said alone.
        self.noise = set(noise)
        # Written forms made equivalent ("que il" -> "qu'il").
        self.contractions = {
            tuple(full.split()): short for full, short in contractions.items()
        }
        self.dates = sorted(
            ((tuple(expr.split()), days) for expr, days in dates.items()),
            key=lambda d: -len(d[0]),
        )


LANGUAGES = {
    "fr": Language(
        fillers=["euh", "hein", "attends", "bonjour", "coucou"],
        noise=["dis", "lapin", "nabaztag"],
        contractions={
            "que il": "qu'il",
            "que elle": "qu'elle",
            "je le": "j'le",
        },
        dates={
            "aujourd'hui": 0,
            "d'aujourd'hui": 0,
            "maintenant": 0,
            "ce matin": 0,
            "cet après-midi": 0,
            "ce soir": 0,
            "dans l'heure": 0,
            "demain": 1,
            "de demain": 1,
            "demain matin": 1,
            "demain après-midi": 1,
            "demain soir": 1,
            "après-demain": 2,
        },
    ),
    "en": Language(
        fillers=["eh", "uh", "um", "wait", "hello", "he"],
        noise=["rabbit", "nabaztag"],
        contractions={},
        dates={
            "today": 0,
            "today's": 0,
            "right now": 0,
            "now": 0,
            "this morning": 0,
            "this afternoon": 0,
            "this evening": 0,
            "tonight": 0,
            "within next hour": 0,
            "tomorrow": 1,
            "tomorrow's": 1,
            "tomorrow morning": 1,
            "tomorrow afternoon": 1,
            "tomorrow evening": 1,
        },
    ),
}


def normalize(text: str) -> List[str]:
    """
    Lower case words, typographic apostrophes replaced, punctuation removed.
    Hyphens are kept (as in the ASR vocabulary: "dis-moi", "guili-guili")
    but "guili-guili" and "guili guili" are then made equivalent by
    tokens().
    """
    text = unicodedata.normalize("NFC", text.lower())
    text = text.replace("’", "'").replace("`", "'")
    text = re.sub(r"[^\w'\- <>]", " ", text)
    return text.split()


def tokens(words: List[str]) -> List[str]:
    """
    Words used for comparison: hyphenated words split ("dis-moi" and
    "dis moi" are the same thing).
    """
    result = []
    for word in words:
        if word in (DATE, FIRSTNAME):
            result.append(word)
        elif word == "d'":
            result.append("de")
        else:
            result.extend(w for w in word.split("-") if w)
    return result


class Utterance:
    def __init__(self, intent: str, words: List[str]):
        self.intent = intent
        self.words = tokens(words)
        self.has_date = DATE in self.words
        # Also match the sentence without its optional date
        self.words_no_date = [w for w in self.words if w != DATE]


class NLU:
    """
    Class handling natural language understanding.
    """

    LANGUAGES = {
        "en_US": "en",
        "en_GB": "en",
        "fr_FR": "fr",
    }
    DEFAULT_LOCALE = "fr_FR"
    # Minimum similarity (0..1) with the closest utterance.
    THRESHOLD = 0.6

    @staticmethod
    def get_locale(locale):
        if locale in NLU.LANGUAGES:
            return locale
        else:
            return NLU.DEFAULT_LOCALE

    def __init__(self, locale, base_dir=None):
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.utterances: List[Utterance] = []
        self.firstnames: Dict[str, str] = {}
        self.weights: Dict[str, float] = {}
        self.language = LANGUAGES[NLU.LANGUAGES[NLU.get_locale(locale)]]
        self._load_model(locale, base_dir)
        self._compute_weights()

    def _load_model(self, locale, base_dir):
        try:
            lang = NLU.LANGUAGES[NLU.get_locale(locale)]
            basepath = Path(base_dir or settings.BASE_DIR)
            for path in sorted(basepath.glob(f"*/nlu/intent_{lang}.yaml")):
                with open(path, encoding="utf-8") as f:
                    for doc in yaml.safe_load_all(f):
                        if doc:
                            self._load_doc(doc)
        except Exception:
            print(traceback.format_exc())

    def _load_doc(self, doc):
        if doc.get("type") == "entity":
            if doc.get("name") == "nabaztag/firstname":
                for value in doc.get("values", []):
                    name = " ".join(normalize(str(value)))
                    self.firstnames[name] = name
            return
        if doc.get("type") != "intent":
            return
        intent = doc["name"]
        for utterance in doc.get("utterances") or []:
            text = SLOT_RE.sub(
                lambda m: " "
                + (DATE if m.group("slot") == "date" else FIRSTNAME)
                + " ",
                str(utterance),
            )
            words = self._contract(normalize(text))
            if words:
                self.utterances.append(Utterance(intent, words))

    def _compute_weights(self):
        """
        Inverse document frequency of each word, documents being intents,
        squared so that words shared by many intents ("est-ce que tu
        pourrais me donner") count little next to specific ones.
        """
        intents: Dict[str, set] = {}
        for utterance in self.utterances:
            intents.setdefault(utterance.intent, set()).update(utterance.words)
        count = max(len(intents), 1)
        frequency: Dict[str, int] = {}
        for words in intents.values():
            for word in words:
                frequency[word] = frequency.get(word, 0) + 1
        self.weights = {
            word: math.log(1 + count / freq) ** 2
            for word, freq in frequency.items()
        }

    def _weight(self, word):
        # Unknown words weigh as much as an average word.
        return self.weights.get(word, 1.0)

    def _similarity(self, words, candidate):
        matcher = difflib.SequenceMatcher(
            None, words, candidate, autojunk=False
        )
        matched = sum(
            self._weight(w)
            for block in matcher.get_matching_blocks()
            for w in words[block.a : block.a + block.size]
        )
        total = sum(map(self._weight, words)) + sum(
            map(self._weight, candidate)
        )
        return 2 * matched / total if total else 0.0

    async def interpret(self, string):
        """
        Interpret string from asr.
        Return None if interpretation failed.
        """
        future = self.executor.submit(lambda s=string: self._interpret(s))
        return future.result()

    def _interpret(self, string):
        try:
            if not string:
                return None
            words = self._contract(
                [
                    w
                    for w in normalize(string)
                    if w not in self.language.fillers
                ]
            )
            if not words or (
                len(words) == 1 and words[0] in self.language.noise
            ):
                return None
            slots = {}
            words, days = self._extract_date(words)
            if days is not None:
                date = datetime.date.today() + datetime.timedelta(days=days)
                slots["date"] = date.strftime("%Y-%m-%d 00:00:00 +00:00")
            words, firstname = self._extract_firstname(words)
            if firstname is not None:
                slots["firstname"] = firstname
            intent = self._closest_intent(tokens(words))
            if intent is None:
                return None
            result = {"intent": intent}
            result.update(slots)
            return result
        except Exception:
            print(traceback.format_exc())
            return None

    def _contract(self, words: List[str]) -> List[str]:
        result: List[str] = []
        i = 0
        while i < len(words):
            pair = tuple(words[i : i + 2])
            if pair in self.language.contractions:
                result.append(self.language.contractions[pair])
                i += 2
            else:
                result.append(words[i])
                i += 1
        return result

    def _extract_date(
        self, words: List[str]
    ) -> Tuple[List[str], Optional[int]]:
        for expr, days in self.language.dates:
            n = len(expr)
            for i in range(len(words) - n + 1):
                if tuple(words[i : i + n]) == expr:
                    return words[:i] + [DATE] + words[i + n :], days
        return words, None

    def _extract_firstname(
        self, words: List[str]
    ) -> Tuple[List[str], Optional[str]]:
        if not self.firstnames:
            return words, None
        for i, word in enumerate(words):
            name = word
            if name.startswith("d'"):
                name = name[2:]
            if name in self.firstnames:
                prefix = ["de"] if word.startswith("d'") else []
                return words[:i] + prefix + [FIRSTNAME] + words[i + 1 :], name
        return words, None

    def _closest_intent(self, words: List[str]) -> Optional[str]:
        best_score = 0.0
        best_intent = None
        has_date = DATE in words
        for utterance in self.utterances:
            candidates = [utterance.words]
            if utterance.has_date and not has_date:
                candidates = [utterance.words_no_date]
            for candidate in candidates:
                score = self._similarity(words, candidate)
                if score > best_score:
                    best_score = score
                    best_intent = utterance.intent
                    if score == 1.0:
                        return best_intent
        if best_score >= NLU.THRESHOLD:
            return best_intent
        return None
