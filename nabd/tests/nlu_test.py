import asyncio
import datetime
import unittest
from pathlib import Path

from nabd.nlu import NLU

from .jsgf import Grammar

GRAMMARS = Path(__file__).parents[2] / "asr"

# Grammar rule (asr/nabaztag-grammar-*.jsgf) -> intent
GRAMMAR_INTENTS = {
    "weather": "nabweatherd/forecast",
    "airquality": "nabairqualityd/forecast",
    "8ball": "nab8balld/8ball",
    "surprise": "nabsurprised/surprise",
    "carrot": "nabsurprised/carrot",
    "autopromo": "nabsurprised/autopromo",
    "birthday": "nabsurprised/birthday",
    "taichi": "nabtaichid/taichi",
    "clock": "nabclockd/clock",
    "sleep": "nabclockd/sleep",
}


class TestNLU(unittest.TestCase):
    def setUp(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

    def interpret(self, nlu, str):
        task = self.loop.create_task(nlu.interpret(str))
        self.loop.run_until_complete(task)
        return task.result()

    def test_en(self):
        nlu = NLU("en_US")
        result = self.interpret(nlu, "i'm trying to think but nothing happens")
        if result is not None:
            self.assertEqual(result["intent"], "nabclockd/sleep")

        result = self.interpret(nlu, "what's the weather like today")
        self.assertEqual(result["intent"], "nabweatherd/forecast")
        today = datetime.datetime.strftime(
            datetime.datetime.now(), "%Y-%m-%d 00:00:00 +00:00"
        )
        self.assertEqual(result["date"], today)

        result = self.interpret(nlu, "tell me a joke")
        self.assertEqual(result["intent"], "nabsurprised/surprise")

        result = self.interpret(nlu, "make me laugh")
        self.assertEqual(result["intent"], "nabsurprised/surprise")

        result = self.interpret(nlu, "should i go outside today")
        self.assertEqual(result["intent"], "nabairqualityd/forecast")
        today = datetime.datetime.strftime(
            datetime.datetime.now(), "%Y-%m-%d 00:00:00 +00:00"
        )
        self.assertEqual(result["date"], today)

    def test_fr(self):
        nlu = NLU("fr_FR")
        result = self.interpret(nlu, "blablabla")
        self.assertEqual(result, None)

        result = self.interpret(nlu, "météo")
        self.assertEqual(result["intent"], "nabweatherd/forecast")
        self.assertNotIn("date", result)

        result = self.interpret(nlu, "est-ce qu'il va pleuvoir aujourd'hui")
        self.assertEqual(result["intent"], "nabweatherd/forecast")
        today = datetime.datetime.strftime(
            datetime.datetime.now(), "%Y-%m-%d 00:00:00 +00:00"
        )
        self.assertEqual(result["date"], today)

        result = self.interpret(nlu, "guili guili")
        self.assertEqual(result["intent"], "nabsurprised/surprise")

        result = self.interpret(nlu, "fais-moi rire")
        self.assertEqual(result["intent"], "nabsurprised/surprise")

        result = self.interpret(nlu, "c'est pas un peu pollué aujourd'hui")
        self.assertEqual(result["intent"], "nabairqualityd/forecast")
        today = datetime.datetime.strftime(
            datetime.datetime.now(), "%Y-%m-%d 00:00:00 +00:00"
        )
        self.assertEqual(result["date"], today)

    def test_firstname(self):
        nlu = NLU("fr_FR")
        result = self.interpret(nlu, "c'est l'anniversaire d'émile")
        self.assertEqual(result["intent"], "nabsurprised/birthday")
        self.assertEqual(result["firstname"], "émile")

    def test_tomorrow(self):
        nlu = NLU("fr_FR")
        result = self.interpret(nlu, "quel temps fera-t-il demain")
        self.assertEqual(result["intent"], "nabweatherd/forecast")
        tomorrow = datetime.datetime.strftime(
            datetime.datetime.now() + datetime.timedelta(days=1),
            "%Y-%m-%d 00:00:00 +00:00",
        )
        self.assertEqual(result["date"], tomorrow)

    def test_noise(self):
        nlu = NLU("fr_FR")
        for sentence in ("lapin", "euh", "bonjour nabaztag", ""):
            self.assertIsNone(self.interpret(nlu, sentence), sentence)

    def check_grammar(self, locale, lang):
        """
        Every sentence the ASR can recognize is understood.
        """
        nlu = NLU(locale)
        grammar = Grammar(GRAMMARS / f"nabaztag-grammar-{lang}.jsgf")
        errors = []
        for rule, intent in GRAMMAR_INTENTS.items():
            if rule not in grammar.rules:
                continue
            for sentence in grammar.expand(rule, 3000):
                result = nlu._interpret(sentence)
                if result is None or result["intent"] != intent:
                    errors.append(f"{sentence} -> {result}")
        self.assertEqual(errors, [])

    def test_grammar_fr(self):
        self.check_grammar("fr_FR", "fr")

    def test_grammar_en(self):
        self.check_grammar("en_US", "en")
