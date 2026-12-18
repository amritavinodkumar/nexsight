"""Text normalisation shared by the classifier, embedder and retrieval."""
import re
from html import unescape

STOPWORDS = set("""a an the and or but if then else of to in on at by for with about against between into through during
before after above below from up down out off over under again further once here there when where why how all any both each
few more most other some such no nor not only own same so than too very s t can will just don should now i me my myself we
our ours you your yours he him his she her it its they them their what which who whom this that these those am is are was
were be been being have has had having do does did doing would could ought im ive id youre hes shes its were theyre lets
also please pls sir maam madam ma'am mam hi hello hey dear thanks thank ok okay yes yeah guys everyone anyone someone one
get got us today tomorrow yesterday still again even really already like know want need think going go said say tell""".split())

# Canonicalise near-synonyms so lexical embeddings group paraphrases.
SYNONYMS = {
    "laboratory": "lab", "labs": "lab", "broken": "notworking", "faulty": "notworking", "dead": "notworking",
    "damaged": "notworking", "malfunctioning": "notworking", "defective": "notworking",
    "oscilloscopes": "oscilloscope", "cro": "oscilloscope", "dso": "oscilloscope", "scopes": "oscilloscope",
    "projectors": "projector", "beamer": "projector", "wifi": "wifi", "wi-fi": "wifi", "internet": "wifi",
    "network": "wifi", "exams": "exam", "examination": "exam", "examinations": "exam", "test": "exam",
    "midsem": "midterm", "mid-sem": "midterm", "mids": "midterm", "assignments": "assignment",
    "deadline": "deadline", "due": "deadline", "submission": "submit", "submitting": "submit",
    "submitted": "submit", "timetable": "timetable", "schedule": "timetable", "clash": "clash",
    "clashes": "clash", "overlapping": "clash", "overlap": "clash", "ac": "aircon", "fans": "fan",
    "toilets": "washroom", "restroom": "washroom", "washrooms": "washroom", "computers": "computer",
    "systems": "computer", "pcs": "computer", "pc": "computer", "marks": "marks", "grades": "marks",
    "grading": "marks", "evaluation": "marks", "results": "result", "attendance": "attendance",
    "normalisation": "normalization", "normal": "normal", "dbms": "dbms", "sql": "sql", "queries": "query",
    "hostel": "hostel", "mess": "canteen", "canteen": "canteen", "fees": "fee", "scholarships": "scholarship",
    "library": "library", "books": "book", "syllabus": "syllabus", "portion": "syllabus", "portions": "syllabus",
    "notworking": "notworking", "slow": "slow", "unavailable": "unavailable",
    "clarify": "clarify", "clarification": "clarify", "explain": "explain", "doubts": "doubt",
}

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#'\-]*")
NOT_WORKING_RE = re.compile(r"\b(not|isn'?t|aren'?t|doesn'?t|don'?t|never)\s+(working|work|functional|functioning|switching on|turning on)\b")
TAG_RE = re.compile(r"<[^>]+>")


def html_to_text(html: str) -> str:
    if not html:
        return ""
    html = re.sub(r"<at[^>]*>(.*?)</at>", r"@\1", html, flags=re.I | re.S)
    html = re.sub(r"<(br|/p|/div|/li)[^>]*>", "\n", html, flags=re.I)
    return re.sub(r"\n{3,}", "\n\n", unescape(TAG_RE.sub("", html))).strip()


def normalize(text: str) -> str:
    t = text.lower()
    t = NOT_WORKING_RE.sub(" notworking ", t)
    t = re.sub(r"https?://\S+", " url ", t)
    return t


def tokens(text: str, keep_stop: bool = False) -> list[str]:
    out = []
    for tok in TOKEN_RE.findall(normalize(text)):
        tok = tok.strip("'-")
        if not tok:
            continue
        tok = SYNONYMS.get(tok, tok)
        if len(tok) > 4 and tok.endswith("s") and not tok.endswith(("ss", "us", "is", "ics")):
            tok = SYNONYMS.get(tok[:-1], tok[:-1])
        if keep_stop or (tok not in STOPWORDS and len(tok) > 1):
            out.append(tok)
    return out


def content_bigrams(toks: list[str]) -> list[str]:
    return [f"{a} {b}" for a, b in zip(toks, toks[1:])]


def excerpt(text: str, n: int = 220) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


# Concept layer: paraphrases of the same institutional concern share a concept feature in the embedding.
_CONCEPT_WORDS = {
    "stress": "stress stressed overwhelmed overwhelming anxious anxiety burnt burnout burned cope coping exhausted "
              "slept sleep pressure panic hopeless",
    "scholarship": "scholarship stipend disbursement disbursed credited merit",
    "delay": "delayed delay pending waiting hasn't haven't yet update",
    "deadline": "deadline submit date dates due",
    "conflict": "conflicting different version which correct final confusing clarity contradict",
    "malfunction": "notworking stopped repair repaired fixing fixed replacement trace jumping",
    "network": "wifi router disconnecting disconnect timing timeout online judge",
    "clash": "clash same slot overlaps",
    "syllabus": "syllabus unit included portion midterm",
    "scope": "oscilloscope probe probes bench",
    "water": "water cooler drinking",
    "projector": "projector presentation",
    "staffing": "assistant vacant vacancy workload load unmanageable",
    "procurement": "purchase procurement budget approval accounts",
}
CONCEPTS: dict[str, str] = {w: c for c, ws in _CONCEPT_WORDS.items() for w in ws.split()}

PROBLEM_RE = __import__("re").compile(
    r"\b(not|no|never|still|again|issue|problem|broken|faulty|delay(ed)?|pending|waiting|vacant|unmanageable|"
    r"affect(ing|s)?|escalate|lost|stressed|overwhelmed|anxious|can'?t|cannot|couldn'?t|unclear|confus(ed|ing)|"
    r"conflicting|different|clash|failed|down|slow|leak(ing)?|dead|stopped|unsafe|disconnect(ing|s)?|drop(ping|s)?|flicker(ing|s)?|crash(ing|es)?)\b", 2)


def has_problem_language(text: str) -> bool:
    return bool(PROBLEM_RE.search(text or ""))
