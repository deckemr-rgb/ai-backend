"""Exact transcript mentions for the extractor. No patient codes or doses originate here."""

import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

DATABASE = Path(__file__).resolve().parents[2] / ".local/consult-vocabulary.sqlite"
KINDS = {
    "who2019.zip": "istilah ICD-10",
    "satusehat.xlsx": "istilah tindakan",
    "fornas.json": "nama obat",
}
WORDS = re.compile(r"[^\W_]+", re.UNICODE)
drug_names: set[str] = set()
terms: dict[str, set[str]] = defaultdict(set)
if DATABASE.is_file():
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        for source, title, alias in db.execute(
            "SELECT file,title,alias FROM term WHERE terminal=1"
        ):
            for value in (title, alias):
                if not value:
                    continue
                name = " ".join(value.casefold().split())
                if len(name) < 3 or not WORDS.search(name):
                    continue
                if source == "fornas.json":
                    drug_names.add(name)
                terms[name].add(KINDS[source])


def mentions(text: str) -> dict[str, str]:
    words = list(WORDS.finditer(text))
    found = {}
    for i, start in enumerate(words):
        for end in reversed(words[i : i + 12]):
            phrase = text[start.start() : end.end()]
            kinds = terms.get(" ".join(phrase.casefold().split()))
            if kinds and len(kinds) == 1:
                found[phrase] = next(iter(kinds))
                break
        if len(found) >= 8:
            break
    return found
