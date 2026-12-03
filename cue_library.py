"""Look up editorial directions by spoken words, keeping exportable assets separate."""

from functools import lru_cache
import json
from pathlib import Path
import unicodedata


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


@lru_cache(maxsize=1)
def library():
    data = json.loads((Path(__file__).parent / "desk" / "cue-library.json").read_bytes())
    cases = {case["id"]: case for case in data["cases"]}
    return [(recipe, cases[recipe["project"]]) for recipe in data["recipes"]]


def entry(recipe, case, words):
    return {**{key: value for key, value in recipe.items() if key not in ("project", "cues")},
            "case": case, "matchedWords": words}


def search(query, *, limit=5, spoken_only=False):
    if not isinstance(query, str) or not query.strip():
        raise ValueError("请输入口播原句、做法或案例名称。")
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("每次可查看 1 至 50 条做法。")
    term = normalize(query)
    found = []
    for recipe, case in library():
        # A group is an AND condition; alternatives are independent. A lone
        # generic word like “看” must never recommend a shot on its own.
        groups = [group for group in recipe["cues"] if all(word in term for word in group)]
        words = max(groups, key=lambda g: sum(map(len, g)), default=[])
        score = sum(map(len, words))
        if not spoken_only:
            if term == normalize(recipe["id"]):
                score = 1000
            elif len(term) >= 2 and any(term in normalize(field) for field in
                                        (recipe["title"], recipe["style"], case["title"], case["type"])):
                score += 10
        if score:
            found.append((score, recipe, case, words))
    found.sort(key=lambda hit: -hit[0])
    return [entry(recipe, case, words) for _, recipe, case, words in found[:limit]]


def lookup(query=None, limit=5):
    if query is None:
        return {"entries": [{"id": r["id"], "title": r["title"], "case": c["title"]}
                            for r, c in library()]}
    if not isinstance(query, str) or len(query) > 2000:
        raise ValueError("单句检索最多 2000 字，长稿请用逐句推荐。")
    return {"query": query, "matches": search(query, limit=limit)}
