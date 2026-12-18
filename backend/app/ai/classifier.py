"""Local institutional message classifier (engine "local-v1").

A transparent, weighted-evidence classifier: each category accumulates evidence from phrase patterns, the
conversation context (audience, subject, sender type) and the thread. Every decision records its evidence in
`rationale` so reviewers can see *why* a message was classified. An LLM provider can be configured to refine
borderline results (see ai/llm.py), but nothing depends on it.
"""
import re
from dataclasses import dataclass, field

CATEGORY_LABELS = {
    "academic_question": "Academic question", "examination": "Examination concern", "assignment": "Assignment doubt",
    "timetable": "Timetable issue", "faculty_concern": "Faculty concern", "student_welfare": "Student welfare",
    "infrastructure": "Infrastructure problem", "administrative": "Administrative issue",
    "communication_gap": "Communication gap", "harassment": "Harassment", "bullying": "Bullying",
    "suspicious": "Suspicious message", "scam": "Potential scam", "urgent": "Urgent concern",
    "general": "General discussion",
}

P = lambda *xs: [re.compile(x, re.I) for x in xs]  # noqa: E731

PATTERNS: dict[str, list[tuple[re.Pattern, float]]] = {}


def _add(cat: str, weight: float, *regexes: str):
    PATTERNS.setdefault(cat, []).extend((r, weight) for r in P(*regexes))


_add("examination", 1.4, r"\b(exam|exams|examination|midterm|mid-?sem|end-?sem|finals?|quiz|viva|internal assessment|ia[- ]?[12]|cat[- ]?[12])\b")
_add("examination", 1.0, r"\b(syllabus|portion|question paper|hall ticket|admit card|revaluation|re-?eval|marks?|grades?|result)\b")
_add("assignment", 1.5, r"\b(assignment|homework|lab record|record book|submission|submit|deadline|due date|mini[- ]?project|report submission)\b")
_add("assignment", 0.6, r"\b(extension|late submission|plagiarism|upload(ed)? (on|to) (teams|moodle|portal))\b")
_add("timetable", 1.6, r"\b(time ?table|schedule|rescheduled?|clash(es|ing)?|overlap(ping)?|slot|period|class timing|shifted to)\b")
_add("infrastructure", 1.6, r"\b(projector|oscilloscope|cro|dso|lab equipment|equipment|computers?|pcs?|systems? in lab|wi-?fi|internet|network|router|ac|air ?con|fan|lights?|washroom|toilet|water cooler|drinking water|power cut|bench|smart ?board|lift|elevator|generator|leak(ing)?|ceiling)\b")
_add("infrastructure", 1.0, r"\b(not working|broken|faulty|damaged|out of order|dead|malfunction|repair|replace|no power|keeps? (crashing|disconnecting)|too slow)\b")
_add("administrative", 1.5, r"\b(fee|fees|scholarship|bonafide|certificate|id card|attendance (shortage|condonation)|registration|admission|transcript|office|refund|form|portal|erp|hostel allotment|bus pass|transport)\b")
_add("student_welfare", 1.6, r"\b(stress(ed)?|anxious|anxiety|depress(ed|ion)|overwhelm(ed|ing)|burn(ed|t)? ?out|can'?t cope|mental health|counsel(l)?or|lonely|homesick|panic|not sleeping|unsafe|feel(ing)? (low|hopeless))\b")
_add("student_welfare", 1.2, r"\b(he|she|they|someone|seniors?) (keeps?|kept|has been|have been) (calling|mocking|teasing|messaging|harassing|threatening|bullying) me\b",
     r"\b(being|been|got) (bullied|harassed|ragged|threatened)\b", r"\bragging\b")
_add("faculty_concern", 1.3, r"\b(workload|teaching load|lab budget|budget|purchase request|procurement|approval pending|staff meeting|faculty meeting|appraisal|substitution|leave sanction|no lab assistant|lab assistant|research grant|fdp|accreditation|naac|nba|course file)\b")
_add("communication_gap", 1.5, r"\b(no (one|body) (informed|told|replied|responded)|wasn'?t informed|weren'?t informed|not informed|no response|nobody responded|no update|still waiting|haven'?t heard|no clarity|conflicting (information|instructions)|which (one|version) is (correct|final)|different (instructions|dates))\b")
_add("academic_question", 1.2, r"\b(doubt|confused|don'?t understand|didn'?t understand|not clear|unclear|explain|clarify|difference between|how (do|does|to|is)|why (do|does|is)|what is|derive|derivation|example of|solve|solution)\b")
_add("academic_question", 0.8, r"\b(normali[sz]ation|bcnf|3nf|er diagram|sql|join|transaction|deadlock|paging|scheduling|semaphore|linked list|tree|graph|complexity|fourier|laplace|z-?transform|thermodynamics|entropy|bending moment|beam|truss|surveying|marketing mix|balance sheet|ratio analysis|vlsi|cmos|op-?amp|integration|differential equation|matrix|eigen)\b")
_add("urgent", 1.6, r"\b(urgent|urgently|asap|immediately|emergency|right now|today itself|before tomorrow|last date (is )?today|help!+)\b")

SUBJECTS = {
    "DBMS": r"\b(dbms|database|normali[sz]ation|bcnf|3nf|2nf|er diagram|sql|join|transaction|acid|relational)\b",
    "Operating Systems": r"\b(operating systems?|\bos\b|deadlock|paging|semaphore|process scheduling|scheduling|thread|mutex)\b",
    "Data Structures": r"\b(data structures?|linked list|stack|queue|binary tree|bst|heap|hashing|graph traversal)\b",
    "Computer Networks": r"\b(computer networks?|tcp|udp|subnet|osi|routing|ip address)\b",
    "Signals & Systems": r"\b(signals? (and|&) systems|fourier|laplace|z-?transform|convolution)\b",
    "Analog Electronics": r"\b(op-?amp|amplifier|transistor|bjt|mosfet|analog)\b",
    "VLSI Design": r"\b(vlsi|cmos|verilog|layout|fabrication)\b",
    "Thermodynamics": r"\b(thermodynamics|entropy|enthalpy|carnot|rankine)\b",
    "Fluid Mechanics": r"\b(fluid|bernoulli|viscosity|reynolds)\b",
    "Structural Analysis": r"\b(structural|bending moment|shear force|beam|truss)\b",
    "Surveying": r"\b(surveying|theodolite|levelling|total station)\b",
    "Marketing Management": r"\b(marketing|marketing mix|segmentation|branding)\b",
    "Financial Accounting": r"\b(accounting|balance sheet|ratio analysis|ledger|depreciation)\b",
    "Engineering Mathematics": r"\b(matrix|matrices|eigen|differential equation|integration|calculus|probability)\b",
}
SUBJECT_RE = {k: re.compile(v, re.I) for k, v in SUBJECTS.items()}

QUESTION_START = re.compile(r"^\s*(?:(?:sir|ma'?am|mam|madam|hi|hello|hey|dear \w+|good (?:morning|afternoon|evening)(?: \w+)?)[,!\s]+)?(what|how|why|when|where|which|who|whom|whose|can|could|would|will|is|are|am|do|does|did|should|shall|may|has|have|any (update|idea|news))\b", re.I)
REQUEST = re.compile(r"\b(please (explain|clarify|help|share|tell|confirm|check|let (me|us) know|upload)|can (you|someone|anyone|u) (explain|clarify|help|share|tell|confirm|check)|i (have|had) a doubt|need (help|clarification)|kindly (clarify|explain|confirm|share)|could you (please )?(explain|clarify|share|confirm)|is it (possible|okay|ok)|i don'?t understand|i'?m confused|not clear)\b", re.I)
SMALLTALK = re.compile(r"^\s*(how are you|what'?s up|sup|good (morning|afternoon|evening|night)|hi+|hello+|hey+|thanks?( you)?( so much)?( sir| ma'?am| mam)?|thank u|ok(ay)?|noted|sure|great|cool|lol|haha+|congrats.*|happy birthday.*|see you.*|anyone up\??|who'?s coming.*)[\s!.?]*$", re.I)
DEFERRAL = re.compile(r"\b(will (check|confirm|update|get back|let you know|look into|share)|let me (check|confirm|get back|find out)|get back to you|i'?ll (check|confirm|update|get back|look into)|checking with|will inform)\b", re.I)
CLARIFY_BACK = re.compile(r"\b(which (question|problem|part|section|one)|what do you mean|can you (share|send|show|be more specific)|could you (share|clarify)|send (a )?(screenshot|photo|pic)|which (lab|class|room)|which \w+ do you mean|do you mean (the|a)\b|are you (asking|referring) (about|to))\b", re.I)
GRATITUDE = re.compile(r"\b(thanks?|thank you|thank u|got it|understood|that helps|makes sense|clear now|resolved)\b", re.I)
STILL_CONFUSED = re.compile(r"\b(still (not clear|confused|don'?t understand|unclear|not working|waiting)|doesn'?t answer|didn'?t answer|but what about)\b", re.I)

HANDLER_BY_CATEGORY = {
    "academic_question": "teacher", "assignment": "teacher", "examination": "teacher", "timetable": "coordinator",
    "infrastructure": "admin_officer", "administrative": "admin_officer", "faculty_concern": "hod",
    "communication_gap": "hod", "student_welfare": "welfare_officer", "harassment": "welfare_officer",
    "bullying": "welfare_officer", "scam": "it_admin", "suspicious": "it_admin", "urgent": "hod",
    "general": None,
}


@dataclass
class MsgContext:
    text: str
    sender_type: str = "unknown"  # student | faculty | staff | unknown
    audience: str = "mixed"  # student_class | faculty | leadership | mixed
    conv_subject: str | None = None
    is_reply: bool = False


@dataclass
class Classification:
    category: str
    scores: dict
    is_question: bool
    conversational: bool
    subject: str | None
    urgency: float
    confidence: float
    requires_response: bool
    suggested_handler: str | None
    rationale: dict = field(default_factory=dict)


def detect_question(text: str) -> tuple[bool, list[str]]:
    why = []
    t = text.strip()
    if SMALLTALK.match(t):
        return False, ["small-talk pattern"]
    if "?" in t:
        why.append("question mark")
    for sentence in re.split(r"(?<=[.!?\n])\s+", t):
        if QUESTION_START.match(sentence) and len(sentence.split()) >= 3:
            why.append("interrogative opening")
            break
    if REQUEST.search(t):
        why.append("request for help/clarification")
    return bool(why), why


def classify(ctx: MsgContext) -> Classification:
    text = ctx.text or ""
    scores: dict[str, float] = {}
    evidence: dict[str, list[str]] = {}
    for cat, pats in PATTERNS.items():
        for rx, w in pats:
            hits = rx.findall(text)
            if hits:
                h = hits[0] if isinstance(hits[0], str) else next((x for x in hits[0] if x), "")
                scores[cat] = scores.get(cat, 0) + w * min(len(hits), 3) ** 0.5
                evidence.setdefault(cat, []).append(str(h).lower())

    # ---- context priors
    if ctx.audience == "faculty" and ctx.sender_type in ("faculty", "staff"):
        if any(c in scores for c in ("infrastructure", "administrative", "timetable", "communication_gap")):
            scores["faculty_concern"] = scores.get("faculty_concern", 0) + 0.9
            evidence.setdefault("faculty_concern", []).append("raised in a faculty channel")
    if ctx.conv_subject and ctx.audience == "student_class" and "academic_question" in scores:
        scores["academic_question"] += 0.4
    # Infrastructure needs an object AND a malfunction to be a problem, not just a mention.
    if "infrastructure" in scores and len(evidence["infrastructure"]) < 2:
        scores["infrastructure"] *= 0.45

    is_q, q_why = detect_question(text)
    conversational = bool(SMALLTALK.match(text.strip())) or (len(text.split()) <= 3 and not is_q)

    urgency = min(1.0, scores.pop("urgent", 0) / 2.2)
    if "!!" in text:
        urgency = min(1.0, urgency + 0.15)

    # ---- subject
    subject = None
    best = 0
    for name, rx in SUBJECT_RE.items():
        n = len(rx.findall(text))
        if n > best:
            best, subject = n, name
    if not subject and ctx.conv_subject and (is_q or scores):
        subject = ctx.conv_subject

    # ---- choose category
    if scores:
        category = max(scores, key=scores.get)
        top = scores[category]
        total = sum(scores.values())
        margin = top / total if total else 0
        confidence = round(min(0.97, 0.35 + 0.25 * min(top, 2.5) / 2.5 + 0.35 * margin), 2)
    else:
        category = "academic_question" if (is_q and ctx.audience == "student_class" and ctx.sender_type == "student"
                                           and len(text.split()) >= 6) else "general"
        confidence = 0.45 if category == "academic_question" else 0.6
    if conversational:
        category, confidence = "general", 0.85
    if category == "general" and urgency >= 0.6:
        category = "urgent"

    requires_response = bool(
        is_q and not conversational and ctx.sender_type in ("student", "unknown", "staff", "faculty")
        and category not in ("general",)
    ) or (category in ("student_welfare", "communication_gap") and ctx.sender_type == "student")

    return Classification(
        category=category, scores={k: round(v, 2) for k, v in scores.items()}, is_question=is_q and not conversational,
        conversational=conversational, subject=subject, urgency=round(urgency, 2), confidence=confidence,
        requires_response=requires_response, suggested_handler=HANDLER_BY_CATEGORY.get(category),
        rationale={"evidence": evidence, "question_cues": q_why, "context": {"audience": ctx.audience,
                                                                              "sender_type": ctx.sender_type}},
    )


def judge_response(question: str, reply: str, reply_sender_type: str, asker_followups: list[str]) -> str:
    """Classify how a single reply relates to a question."""
    if reply_sender_type in ("faculty", "staff"):
        if CLARIFY_BACK.search(reply) and "?" in reply:
            return "needs_clarification"
        if DEFERRAL.search(reply):
            return "partially_answered"
        if len(reply.split()) >= 4:
            return "answered"
        if GRATITUDE.search(reply) or len(reply.split()) < 4:
            return "partially_answered"
    else:  # peer reply
        if len(reply.split()) >= 6 and not REQUEST.search(reply) and "?" not in reply:
            return "peer_answer"
        if re.search(r"\b(same (doubt|question|issue|problem)|\+1|me too|i also)\b", reply, re.I):
            return "plus_one"
    return "none"


def answer_state(question: str, replies: list[tuple[str, str, bool]]) -> tuple[str, dict]:
    """replies: (text, sender_type, is_from_asker) in time order. Returns (state, details)."""
    state = "unanswered"
    detail = {"faculty_replies": 0, "peer_answers": 0, "plus_ones": 0, "asker_ack": False, "asker_still_confused": False}
    faculty_state = None
    for text, stype, from_asker in replies:
        if from_asker:
            if STILL_CONFUSED.search(text):
                detail["asker_still_confused"] = True
            elif GRATITUDE.search(text):
                detail["asker_ack"] = True
            continue
        j = judge_response(question, text, stype, [])
        if stype in ("faculty", "staff"):
            detail["faculty_replies"] += 1
            if j == "answered" or faculty_state is None or (faculty_state == "needs_clarification" and j != "none"):
                faculty_state = j if j != "none" else faculty_state
        elif j == "peer_answer":
            detail["peer_answers"] += 1
        elif j == "plus_one":
            detail["plus_ones"] += 1
    if faculty_state and faculty_state != "none":
        state = faculty_state
    elif detail["peer_answers"]:
        state = "answered" if detail["asker_ack"] else "partially_answered"
    if state == "answered" and detail["asker_still_confused"]:
        state = "partially_answered"
    return state, detail
