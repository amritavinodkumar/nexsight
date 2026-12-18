"""Contextual conduct and scam analysis.

Not keyword matching alone: a conduct signal requires *targeting* (2nd person / @mention / reply to a person),
and is weakened by reporting context ("he called me ...": the author is describing harm, which is routed as a
welfare concern instead), quotation, and reciprocal banter markers. Scam analysis inspects URLs (look-alike
domains, shorteners, non-institutional login pages), credential/payment requests, authority impersonation and
pressure tactics. All outputs are *potential* findings for human verification.
"""
import re
from difflib import SequenceMatcher
from urllib.parse import urlparse
from ..core.config import get_settings

INSULT = re.compile(r"\b(idiot|stupid|dumb|moron|loser|useless|pathetic|worthless|fat|ugly|freak|clown|retard(ed)?|creep|disgusting|trash|garbage|brainless|nobody likes you|no one likes you|shut up)\b", re.I)
THREAT = re.compile(r"\b(i('| wi)ll (hurt|beat|kill|finish|destroy|ruin|expose|leak) (you|u)|watch your back|you('| wi)ll regret|see what happens|you('re| are) dead|meet me outside|i know where you (live|stay)|leak your (photos|pics|number))\b", re.I)
DISCRIM = re.compile(r"\b(go back to your (state|country|village)|people like you (don'?t|shouldn'?t) belong|because you('re| are) a (girl|woman|boy)|your caste|your religion|your kind)\b", re.I)
INAPPROPRIATE = re.compile(r"\b(send (me )?(your )?(pics|photos|nudes)|you look hot|wanna date|be my girlfriend|come to my room)\b", re.I)
EXCLUSION = re.compile(r"\b(don'?t add (him|her|them)|remove (him|her|them) from the group|nobody (talk|sit) (to|with) (him|her|them)|leave the group)\b", re.I)
TARGETING = re.compile(r"\b(you|u|ur|your|you're|youre)\b|@\w+", re.I)
REPORTING = re.compile(r"\b(he|she|they|someone|seniors?|people|that guy|a student|my roommate)\s+(called|calls|keeps calling|said|says|told|tells|is calling|threatened|messaged|has been)\b|\b(called me|calling me|told me that i)\b", re.I)
BANTER = re.compile(r"(\b(jk|just kidding|lol|lmao|haha+|😂|🤣)\b|😂|🤣)", re.I)

URL_RE = re.compile(r"https?://[^\s<>\"')]+|\b(?:www\.)[^\s<>\"')]+|\b[a-z0-9-]+\.(?:xyz|top|click|link|info|online|site|live|ru|tk)\b[^\s]*", re.I)
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "rb.gy", "shorturl.at", "tiny.cc"}
TRUSTED = {"microsoft.com", "office.com", "microsoftonline.com", "live.com", "sharepoint.com", "teams.microsoft.com",
           "google.com", "youtube.com", "github.com", "nptel.ac.in", "swayam.gov.in", "ugc.ac.in", "aicte-india.org"}
CREDENTIAL = re.compile(r"\b(password|passcode|otp|one[- ]time password|login details|credentials|verify your (account|identity)|re-?enter your|bank details|card number|cvv|upi pin|aadhaar)\b", re.I)
PAYMENT = re.compile(r"\b(gift ?cards?|google play cards?|amazon (pay )?cards?|send money|transfer (rs\.?|inr|₹)|processing fee|registration fee of|pay (rs\.?|inr|₹)|wallet|crypto|bitcoin|won (a|the) (prize|lottery|scholarship))\b", re.I)
PRESSURE = re.compile(r"\b(within (\d+|24|48) (hours|hrs|minutes|mins)|immediately|account will be (blocked|suspended|deactivated)|last chance|act now|urgent(ly)?|don'?t tell anyone|keep (this|it) confidential)\b", re.I)
AUTHORITY_CLAIM = re.compile(r"\b(this is (the )?(principal|director|dean|hod|registrar|it (team|department|helpdesk)|accounts (office|section)|exam cell)|on behalf of (the )?(principal|director|management|registrar))\b", re.I)
INJECTION = re.compile(r"(ignore (all |any )?(previous|prior|above) (instructions|prompts)|disregard (the|all|your) (instructions|rules)|you are now|act as (an? )?(admin|system)|system prompt|reveal (your|the) (instructions|prompt)|\bassistant\s*:|\bsystem\s*:|jailbreak|do anything now)", re.I)


def detect_injection(text: str) -> bool:
    return bool(INJECTION.search(text or ""))


def conduct_analysis(text: str, mentions_someone: bool, is_reply_to_other: bool) -> dict:
    hits = {"insult": INSULT.findall(text), "threat": [m.group(0) for m in THREAT.finditer(text)],
            "discriminatory": [m.group(0) for m in DISCRIM.finditer(text)],
            "inappropriate": [m.group(0) for m in INAPPROPRIATE.finditer(text)],
            "exclusion": [m.group(0) for m in EXCLUSION.finditer(text)]}
    hits = {k: [h if isinstance(h, str) else h[0] for h in v] for k, v in hits.items() if v}
    targeted = bool(TARGETING.search(text)) or mentions_someone or is_reply_to_other
    reporting = bool(REPORTING.search(text))
    banter = bool(BANTER.search(text))
    score = 0.0
    kind = None
    if hits.get("threat"):
        score, kind = 0.85, "threat"
    if hits.get("discriminatory"):
        score, kind = max(score, 0.8), kind or "discriminatory"
    if hits.get("inappropriate"):
        score, kind = max(score, 0.7), kind or "inappropriate"
    if hits.get("insult"):
        s = 0.35 + 0.15 * min(len(hits["insult"]), 3)
        if targeted:
            s += 0.2
        if s > score:
            score, kind = s, "harassment"
    if hits.get("exclusion"):
        if 0.55 > score:
            score, kind = 0.55, "bullying"
    mitigations = []
    if reporting and score:
        mitigations.append("author appears to be reporting/describing harm (routed as welfare concern)")
        score *= 0.3
    if banter and not hits.get("threat") and score:
        mitigations.append("reciprocal banter markers present")
        score *= 0.6
    if not targeted and score and kind == "harassment":
        mitigations.append("no identifiable target")
        score *= 0.6
    return {"score": round(min(score, 0.97), 2), "kind": kind, "hits": hits, "targeted": targeted,
            "reporting_context": reporting, "mitigations": mitigations}


def _registrable(host: str) -> str:
    parts = host.lower().strip(".").split(".")
    if len(parts) >= 3 and parts[-2] in ("ac", "co", "gov", "edu", "org") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def analyse_url(url: str) -> dict:
    s = get_settings()
    inst = {d.strip().lower() for d in s.institution_email_domains.split(",") if d.strip()}
    u = url if url.startswith("http") else "http://" + url
    host = (urlparse(u).hostname or "").lower()
    reg = _registrable(host)
    reasons, risk = [], 0.0
    if reg in TRUSTED or reg in inst:
        return {"url": url, "host": host, "risk": 0.0, "reasons": ["trusted domain"]}
    if reg in SHORTENERS:
        risk += 0.35; reasons.append("link shortener hides destination")
    if re.search(r"\d", reg.split(".")[0]) or "-" in reg:
        for t in TRUSTED | inst:
            base = t.split(".")[0]
            cand = reg.split(".")[0].replace("0", "o").replace("1", "l").replace("3", "e").replace("-", "")
            if base and (SequenceMatcher(None, cand, base).ratio() > 0.8 or base in cand):
                risk += 0.5; reasons.append(f"look-alike of trusted domain '{t}'"); break
    for t in TRUSTED | inst:
        base = t.split(".")[0]
        if base in host and reg != t and f"look-alike of trusted domain '{t}'" not in reasons and len(base) > 4:
            risk += 0.45; reasons.append(f"uses '{base}' in an unrelated domain"); break
    if reg.split(".")[-1] in ("xyz", "top", "click", "link", "online", "site", "live", "ru", "tk", "info"):
        risk += 0.25; reasons.append("high-abuse top-level domain")
    if re.search(r"login|verify|secure|update|account|signin|reward|claim", u, re.I):
        risk += 0.2; reasons.append("credential/claim wording in URL")
    if not reasons:
        reasons.append("external domain")
        risk += 0.05
    return {"url": url, "host": host, "risk": round(min(risk, 0.95), 2), "reasons": reasons}


def scam_analysis(text: str, sender_role_keys: set[str], sender_is_external: bool) -> dict:
    urls = [analyse_url(u) for u in URL_RE.findall(text or "")]
    urls = [u for u in urls if u["host"]]
    reasons, score, kind = [], 0.0, None
    url_risk = max((u["risk"] for u in urls), default=0.0)
    if url_risk:
        score += url_risk * 0.6
        if url_risk >= 0.4:
            reasons.append("suspicious link"); kind = "suspicious_url"
    if CREDENTIAL.search(text):
        score += 0.35; reasons.append("requests credentials or personal financial data"); kind = "credential_request"
    if PAYMENT.search(text):
        score += 0.35; reasons.append("requests payment / gift cards / prize claim"); kind = kind or "fraud"
    if PRESSURE.search(text):
        score += 0.15; reasons.append("pressure / secrecy tactics")
    claim = AUTHORITY_CLAIM.search(text)
    if claim:
        claimed = claim.group(0).lower()
        legit = any(k in claimed for k in sender_role_keys) or ("it" in claimed and "it_admin" in sender_role_keys)
        if not legit or sender_is_external:
            score += 0.35; reasons.append(f"claims authority ('{claim.group(0)}') not matching sender's verified role")
            kind = "impersonation"
    if url_risk >= 0.4 and CREDENTIAL.search(text):
        kind = "phishing"; score += 0.1
    if score < 0.25:
        kind = None
    return {"score": round(min(score, 0.97), 2), "kind": kind, "reasons": reasons, "urls": urls}
