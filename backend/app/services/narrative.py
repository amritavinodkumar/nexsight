"""Deterministic natural-language summaries generated from computed figures (no invented numbers)."""


def _pl(n, word, plural=None):
    return f"{n} {word if n == 1 else (plural or word + 's')}"


def overview_narrative(exp: str, d: dict, user) -> list[str]:
    out = []
    first = user.display_name.split()[1] if user.display_name.split()[0].endswith(".") and len(user.display_name.split()) > 1 else user.display_name.split()[0]
    if exp in ("institution", "division", "department"):
        sc, ic, q = d["signal_counts"], d["issue_counts"], d["queries"]
        where = {"institution": "across the institution", "division": "across your division",
                 "department": "in your department"}[exp]
        out.append(f"{_pl(sc['total'], 'recurring concern')} detected {where}"
                   + (f"; {sc['high']} high-impact and {sc['rising']} rising or new." if sc["total"] else "."))
        out.append(f"{_pl(ic['open'], 'issue')} open, {ic['awaiting_verification']} awaiting verification"
                   + (f", {ic['overdue']} past due." if ic["overdue"] else "."))
        depts = sorted(d.get("departments", []), key=lambda x: -(x["concern_change"] or 0))
        rising = [x for x in depts if (x["concern_change"] or 0) >= 25 and x["concerns"] >= 5]
        if rising and exp != "department":
            out.append("Concern volume rose most in " + ", ".join(f"{x['code']} (+{x['concern_change']}%)" for x in rising[:3])
                       + f" versus the previous {d['days']} days.")
        new_vol = [x for x in d.get("departments", []) if x["concern_change"] is None and x["concerns"] >= 5
                   and x["concerns"] >= 2 * x["concerns_prev"] + 3]
        if new_vol and exp != "department":
            out.append("Concerns increased from a low base in " + ", ".join(
                f"{x['code']} ({x['concerns_prev']} → {x['concerns']})" for x in new_vol[:3]) + ".")
        stale = sum(x["stale_queries"] for x in d.get("departments", []))
        if q["pending"] or q["follow_up"]:
            out.append(f"{q['pending'] + q['follow_up']} student queries may still need a response"
                       + (f"; {stale} have had no response for more than 3 days." if stale else "."))
        if d.get("security", {}).get("open"):
            out.append(f"{_pl(d['security']['open'], 'potential security or conduct flag')} awaiting human review.")
    elif exp == "teacher":
        out.append(d["daily_summary"])
        if d["issues"]:
            out.append(f"{_pl(len(d['issues']), 'issue')} assigned to you.")
        if d["queries"]["faqs"]:
            f = d["queries"]["faqs"][0]
            out.append(f"A question on {f['subject'] or 'one topic'} was asked {f['count']} times — a single clarification post may help.")
    elif exp == "welfare":
        out.append(f"{_pl(len(d['incidents']), 'potential conduct flag')} and {_pl(len(d['signals']), 'welfare pattern')} in your queue. All require human judgement.")
    elif exp == "operations":
        out.append(f"{_pl(len(d['issues']), 'open issue')} across the institution.")
    elif exp == "it":
        out.append(f"{_pl(len(d['sources']), 'data source')} configured; {_pl(len(d['incidents']), 'potential scam/phishing flag')}; "
                   f"{_pl(d['unverified_users'], 'staff account')} awaiting mapping verification.")
    return out
