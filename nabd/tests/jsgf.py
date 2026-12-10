"""
Minimal JSGF reader used by tests: expands the Nabaztag grammars into
sentences, to check that the NLU understands everything the ASR can
recognize.
"""

import itertools
import re


def parse_rules(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r"//[^\n]*", "", text)
    rules = {}
    for m in re.finditer(r"(?:public\s+)?<([^>]+)>\s*=(.*?);", text, re.S):
        rules[m.group(1)] = m.group(2)
    return rules


def _tokenize(body):
    return re.findall(r"<[^>]+>|[()\[\]|+]|[^\s()\[\]|+<>]+", body)


def _parse(tokens, pos=0, closing=None):
    """Return (alternatives, pos); each alternative is a list of items."""
    alternatives = [[]]
    while pos < len(tokens):
        tok = tokens[pos]
        if tok == closing:
            return alternatives, pos + 1
        if tok == "|":
            alternatives.append([])
            pos += 1
        elif tok in ("(", "["):
            sub, pos = _parse(tokens, pos + 1, ")" if tok == "(" else "]")
            alternatives[-1].append(("opt" if tok == "[" else "grp", sub))
        elif tok == "+":
            pos += 1  # repetition: once is enough for tests
        else:
            alternatives[-1].append(
                ("ref", tok[1:-1]) if tok.startswith("<") else ("word", tok)
            )
            pos += 1
    return alternatives, pos


class Grammar:
    def __init__(self, path):
        self.rules = {
            name: _parse(_tokenize(body))[0]
            for name, body in parse_rules(path).items()
        }

    def expand(self, rule, limit=200):
        """All sentences (up to limit) of a rule, as strings."""
        return [
            " ".join(s)
            for s in itertools.islice(self._alts(self.rules[rule]), limit)
        ]

    def _alts(self, alternatives):
        for alt in alternatives:
            yield from self._seq(alt)

    def _seq(self, items):
        if not items:
            yield []
            return
        first, rest = items[0], items[1:]
        for head in self._item(first):
            for tail in self._seq(rest):
                yield head + tail

    def _item(self, item):
        kind, value = item
        if kind == "word":
            yield [value]
        elif kind == "ref":
            yield from self._alts(self.rules[value])
        elif kind == "grp":
            yield from self._alts(value)
        else:
            yield []
            yield from self._alts(value)
