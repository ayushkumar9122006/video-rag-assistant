"""Tokens for keyword search and topic labels."""

import math
import re
from collections import Counter
from collections.abc import Sequence

# Keeps terms that matter in lectures whole: 0.01, x^2, c++, f(x) → f, x; o(n^2) → o, n^2.
_TERM = re.compile(r"[a-z]\+\+|[a-z]#|\d+(?:[.,]\d+)+|\w+(?:\^\w+)?(?:'\w+)?")

STOPWORDS = frozenset(
    """
    a about actually all also am an and any are as at be because been being but by can could did
    do does doing don't each for from get go going got had has have he her here him his how i i'm
    if in into is it it's its just kind know let let's like little lot make maybe me more most my
    no not now of off ok okay on one only or other our out over really right say see she so some
    something that that's the their them then there there's these they thing things think this
    those through to too two up us very want was way we we're well were what what's when where
    which while who why will with would yeah you you're your
    """.split()
)


def terms(text: str) -> list[str]:
    """Lowercase search terms without common words. Used for both queries and chunks."""
    found = _TERM.findall(text.lower().replace("’", "'"))
    return [t for t in found if t not in STOPWORDS]


def topics(texts: Sequence[str], count: int = 3) -> list[str]:
    """Label each text with the words that most distinguish it from the others."""
    counted = [Counter(t for t in terms(x) if len(t) > 2 and not t[0].isdigit()) for x in texts]
    seen_in = Counter(t for c in counted for t in c)
    labels = []
    for c in counted:
        scored = sorted(c, key=lambda t: (-c[t] * math.log(1 + len(texts) / seen_in[t]), t))
        labels.append(", ".join(scored[:count]))
    return labels
