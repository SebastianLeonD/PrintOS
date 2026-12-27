"""Recommend guidance only. A route never grants permission to modify files."""
import json
from pathlib import Path
import re


def route(request):
    rules = Path(__file__).resolve().parents[1] / "workflows/routes.json"
    routes = json.loads(rules.read_text(encoding="utf8"))
    text = " ".join(re.findall(r"\w+", request.casefold()))
    matched = {key for key, words in routes.items()
               if any(re.search(r"\b" + re.escape(word) + r"s?\b", text)
                      for word in words)}
    # Bias ambiguous reviews toward read-only. Distinguish "review my
    # design" from "design a part and review it".
    actions = r"(?:make|create|design|redesign|modify|resize|build|draw|print|slice|reslice|fix)"
    action = re.search(r"(?:^|\bthen |\band |\bplease |\bcan you )" + actions + r"\b", text)
    review_only = "review" in matched and (
        not action or re.search(r"\b(?:review only|only review|read only|no changes|no edits)\b", text))
    if review_only:
        matched -= {"design", "print"}
    else:
        matched.update(("design", "print"))
    for key in routes:
        if key in matched:
            yield f"skills/{key}/SKILL.md"
