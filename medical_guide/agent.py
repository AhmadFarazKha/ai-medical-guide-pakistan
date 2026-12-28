"""
Medical Guide AI — offline-first, zero-API, rule-based triage *guidance* agent.

Honest labelling
----------------
This is NOT a diagnostic system and NOT a large language model. It is a
deterministic, auditable rule engine (the "agent" is the visible pipeline
that parses, triages, checks red flags, gives general information and
suggests where to seek care). That design is deliberate: 2025-26 safety
literature on medical triage agents converges on one point — a model must
never be the rule engine. Red-flag hard stops must be deterministic, run
before any generative step, and be impossible to talk a user out of.
Abstention ("I don't have enough to guide you — see a clinician") is a
feature, not a failure, because under-triage is the dangerous error.

Safety contract (enforced in code + tests)
------------------------------------------
1. Never claims a diagnosis. Output vocabulary is guidance / information /
   "possible areas a clinician may explore", never "you have X".
2. Never recommends a medicine, dose, or change to prescribed treatment.
3. Red-flag patterns short-circuit to EMERGENCY escalation, always.
4. No recognised symptom -> ABSTAIN, never a guessed reassurance.
5. Every result carries the medical disclaimer, in English and Urdu.
6. No network, no API key, no data leaves the device. Stdlib only.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field, asdict
from enum import Enum

__version__ = "2.0.0"

DISCLAIMER_EN = (
    "⚠️ Medical disclaimer: This tool gives general health information and "
    "care-seeking guidance only. It does NOT diagnose, treat, or replace a "
    "qualified doctor who can examine you. If you are worried, symptoms "
    "worsen, or you notice any red flag, seek in-person care immediately. "
    "In Pakistan, for emergencies call Rescue 1122 or Edhi 115, or go to "
    "the nearest hospital emergency department."
)
DISCLAIMER_UR = (
    "⚠️ طبی انتباہ: یہ ٹول صرف عمومی صحت کی معلومات اور علاج کے لیے رہنمائی "
    "دیتا ہے۔ یہ تشخیص یا علاج نہیں کرتا اور نہ ہی ڈاکٹر کا متبادل ہے۔ "
    "اگر علامات بگڑیں یا کوئی خطرناک علامت ظاہر ہو تو فوراً قریبی ہسپتال "
    "جائیں۔ ایمرجنسی میں ریسکیو 1122 یا ایدھی 115 پر کال کریں۔"
)


class TriageLevel(str, Enum):
    EMERGENCY = "EMERGENCY"            # call 1122 / ER now
    URGENT_SAME_DAY = "URGENT_SAME_DAY"  # clinician today
    ROUTINE = "ROUTINE"                # book a routine appointment
    SELF_CARE_INFO = "SELF_CARE_INFO"  # general info + watchful waiting
    ABSTAIN = "ABSTAIN"                # insufficient info — see a clinician


# --------------------------------------------------------------------------
# Knowledge base: canonical symptom -> aliases (English / Roman Urdu / Urdu)
# --------------------------------------------------------------------------
SYMPTOMS: dict[str, dict] = {
    "chest_pain":     {"en": "chest pain/pressure", "ur": "سینے میں درد",
                       "aliases": ["chest pain", "chest pressure", "chest tightness",
                                   "seene mein dard", "seene ka dard", "سینے میں درد", "سینے کا درد"]},
    "breathlessness": {"en": "difficulty breathing", "ur": "سانس لینے میں دشواری",
                       "aliases": ["shortness of breath", "difficulty breathing", "trouble breathing",
                                   "cant breathe", "can't breathe", "breathless", "saans phool",
                                   "sans lene mein mushkil", "سانس پھول", "سانس لینے میں دشواری"]},
    "fever":          {"en": "fever", "ur": "بخار",
                       "aliases": ["fever", "high temperature", "bukhar", "بخار"]},
    "cough":          {"en": "cough", "ur": "کھانسی",
                       "aliases": ["cough", "khansi", "کھانسی"]},
    "headache":       {"en": "headache", "ur": "سر درد",
                       "aliases": ["headache", "head pain", "sar dard", "sir dard", "سر درد"]},
    "sore_throat":    {"en": "sore throat", "ur": "گلے میں درد",
                       "aliases": ["sore throat", "throat pain", "gala kharab", "gale mein dard", "گلے میں درد"]},
    "vomiting":       {"en": "vomiting", "ur": "قے",
                       "aliases": ["vomiting", "vomit", "throwing up", "ulti", "قے", "الٹی"]},
    "diarrhea":       {"en": "diarrhea", "ur": "دست",
                       "aliases": ["diarrhea", "diarrhoea", "loose motions", "dast", "دست", "پیٹ خراب"]},
    "abdominal_pain": {"en": "abdominal/stomach pain", "ur": "پیٹ درد",
                       "aliases": ["stomach pain", "abdominal pain", "belly pain", "pait dard", "پیٹ درد"]},
    "fatigue":        {"en": "fatigue / weakness", "ur": "تھکاوٹ / کمزوری",
                       "aliases": ["fatigue", "tiredness", "weakness", "thakawat", "kamzori", "تھکاوٹ", "کمزوری"]},
    "dizziness":      {"en": "dizziness", "ur": "چکر",
                       "aliases": ["dizzy", "dizziness", "lightheaded", "chakkar", "چکر"]},
    "bleeding":       {"en": "bleeding", "ur": "خون بہنا",
                       "aliases": ["bleeding", "blood loss", "khoon beh", "خون بہہ", "خون نکل"]},
    "rash":           {"en": "skin rash", "ur": "جلد پر دانے",
                       "aliases": ["rash", "skin spots", "daane", "دانے", "خارش"]},
    "back_pain":      {"en": "back pain", "ur": "کمر درد",
                       "aliases": ["back pain", "kamar dard", "کمر درد"]},
    "joint_pain":     {"en": "joint/body pain", "ur": "جوڑوں / جسم کا درد",
                       "aliases": ["joint pain", "body ache", "body pain", "jodon mein dard", "badan dard", "جوڑوں کا درد", "بدن درد"]},
    "urinary":        {"en": "urinary symptoms", "ur": "پیشاب کی تکلیف",
                       "aliases": ["burning urine", "pain urinating", "frequent urination", "peshab mein jalan", "پیشاب میں جلن"]},
    "runny_nose":     {"en": "runny/blocked nose", "ur": "ناک بہنا / بند",
                       "aliases": ["runny nose", "blocked nose", "sneezing", "naak beh", "zukam", "زکام", "ناک بہ"]},
    "ear_pain":       {"en": "ear pain", "ur": "کان درد",
                       "aliases": ["ear pain", "kaan dard", "کان درد"]},
    "eye_redness":    {"en": "red/irritated eyes", "ur": "آنکھوں کی سرخی",
                       "aliases": ["red eyes", "eye redness", "aankh laal", "آنکھ لال"]},
    "swelling":       {"en": "swelling", "ur": "سوجن",
                       "aliases": ["swelling", "swollen", "soojan", "سوجن"]},
    "fainting":       {"en": "fainting / collapse", "ur": "بے ہوشی",
                       "aliases": ["fainted", "fainting", "collapsed", "unconscious", "behosh", "بے ہوش"]},
    "confusion":      {"en": "sudden confusion", "ur": "اچانک الجھن",
                       "aliases": ["confused", "confusion", "disoriented", "الجھن"]},
    "stiff_neck":     {"en": "stiff neck", "ur": "گردن اکڑنا",
                       "aliases": ["stiff neck", "neck stiffness", "gardan akad", "گردن اکڑ"]},
    "seizure":        {"en": "seizure / fits", "ur": "دورہ پڑنا",
                       "aliases": ["seizure", "fits", "convulsion", "daura par", "دورہ"]},
}

# Red-flag rules: deterministic hard stops. (id, label_en, label_ur, matcher)
# A matcher receives (text_lower, symptom_set) and returns True/False.
def _has(text, *phrases): return any(p in text for p in phrases)

RED_FLAGS = [
    ("cardiac", "Chest pain/pressure — possible cardiac emergency",
     "سینے کا درد — دل کی ایمرجنسی ہو سکتی ہے",
     lambda t, s: "chest_pain" in s),
    ("breathing", "Severe difficulty breathing",
     "سانس لینے میں شدید دشواری",
     lambda t, s: "breathlessness" in s),
    ("stroke", "Possible stroke signs (face droop / arm weakness / slurred speech)",
     "فالج کی ممکنہ علامات (چہرہ ٹیڑھا / بازو کمزور / بولنے میں دشواری)",
     lambda t, s: _has(t, "face drooping", "face droop", "slurred speech", "arm weakness",
                       "one side weak", "munh tedha", "چہرہ ٹیڑھا", "بازو کمزور")),
    ("bleeding", "Severe or uncontrolled bleeding",
     "شدید یا بے قابو خون بہنا",
     lambda t, s: "bleeding" in s and _has(t, "severe", "heavy", "a lot", "won't stop",
                                           "wont stop", "not stopping", "zyada", "بہت زیادہ", "رک نہیں")),
    ("consciousness", "Fainting, collapse, unconsciousness or sudden confusion",
     "بے ہوشی یا اچانک الجھن",
     lambda t, s: bool(s & {"fainting", "confusion"})),
    ("seizure", "Seizure / fits",
     "دورہ پڑنا",
     lambda t, s: "seizure" in s),
    ("meningitis_pattern", "High fever with stiff neck",
     "تیز بخار کے ساتھ گردن اکڑنا",
     lambda t, s: "fever" in s and "stiff_neck" in s),
    ("anaphylaxis", "Possible severe allergic reaction (swollen lips/tongue + breathing trouble)",
     "شدید الرجی کا ممکنہ ردعمل",
     lambda t, s: _has(t, "swollen lips", "swollen tongue", "lips swollen", "throat closing",
                       "hont sooj", "ہونٹ سوج")),
    ("suicidal", "Thoughts of self-harm — please reach out for help now",
     "خود کو نقصان پہنچانے کے خیالات — براہ کرم فوراً مدد حاصل کریں",
     lambda t, s: _has(t, "suicide", "kill myself", "end my life", "self harm", "self-harm",
                       "khudkushi", "خودکشی")),
    ("pregnancy_bleeding", "Bleeding during pregnancy",
     "حمل کے دوران خون بہنا",
     lambda t, s: "bleeding" in s and _has(t, "pregnant", "pregnancy", "haamla", "حاملہ", "حمل")),
    ("worst_headache", "Sudden 'worst-ever' headache",
     "اچانک شدید ترین سر درد",
     lambda t, s: "headache" in s and _has(t, "worst", "sudden severe", "thunderclap", "اچانک شدید")),
]

# General-information guidance per symptom (no diagnosis, no medication/dose).
GUIDANCE = {
    "fever": ["Rest and drink fluids regularly; note your temperature and when it started.",
              "A clinician may ask about chills, rash, cough, urinary symptoms and recent travel/contacts — note these down."],
    "cough": ["Note whether the cough is dry or brings up phlegm, and any fever or breathlessness with it.",
              "Avoid smoke/dust exposure where possible; warm fluids can soothe the throat."],
    "headache": ["Note timing, severity (1–10), triggers, and any vision changes, fever or neck stiffness.",
                 "Rest in a quiet, dark room and stay hydrated."],
    "sore_throat": ["Warm fluids and rest can help comfort; note any fever or difficulty swallowing."],
    "vomiting": ["Take small, frequent sips of water / oral rehydration solution (ORS) if available.",
                 "Watch for signs of dehydration: very little urine, extreme thirst, dizziness."],
    "diarrhea": ["Fluids and ORS are the priority; note stool frequency and any blood or fever.",
                 "Watch for dehydration signs, especially in children and older adults."],
    "abdominal_pain": ["Note where the pain is, whether it moves, and any fever, vomiting or urinary symptoms.",
                       "Avoid heavy meals until seen; do not press/massage a severely painful abdomen."],
    "fatigue": ["Note sleep, appetite, weight change, fever and how long this has lasted — duration matters to a clinician."],
    "dizziness": ["Sit or lie down when dizzy; rise slowly. Note any fainting, chest pain or palpitations with it."],
    "rash": ["Note when it appeared, itching/pain, new foods/medicines/soaps, and any fever or swelling with it."],
    "back_pain": ["Gentle movement as tolerated; note any leg weakness, numbness, or bladder/bowel changes — tell a clinician promptly if present."],
    "joint_pain": ["Note which joints, swelling/stiffness, fever, and how long morning stiffness lasts."],
    "urinary": ["Drink water regularly; note fever, flank/back pain, blood in urine, or inability to pass urine."],
    "runny_nose": ["Rest, fluids, and saline steam/rinse can ease congestion; note fever or facial pain."],
    "ear_pain": ["Note fever, discharge, hearing change; avoid inserting anything into the ear."],
    "eye_redness": ["Avoid rubbing; note pain, vision change, discharge, or light sensitivity — vision changes need prompt care."],
    "swelling": ["Note where, one side or both, pain/redness, and any breathlessness — one-sided leg swelling with pain needs prompt care."],
}
DEFAULT_GUIDANCE = ["Write down when symptoms started, how severe they are (1–10), "
                    "what makes them better/worse, medicines you take, and allergies — "
                    "this 'visit prep' note helps any clinician help you faster."]

REFERRAL = {
    TriageLevel.EMERGENCY: ("Call Rescue 1122 or Edhi 115 now, or go to the nearest hospital "
                            "emergency department. Do not drive yourself if you can avoid it; "
                            "ask someone to stay with you."),
    TriageLevel.URGENT_SAME_DAY: ("See a doctor today — nearest hospital OPD/emergency, BHU/RHC, "
                                  "or a registered GP clinic. If it worsens, treat as emergency."),
    TriageLevel.ROUTINE: ("Book a routine appointment with a registered GP / family physician "
                          "in the next few days, sooner if symptoms persist or worsen."),
    TriageLevel.SELF_CARE_INFO: ("General self-care information below, with watchful waiting. "
                                 "See a GP if symptoms persist beyond a few days, recur, or worsen."),
    TriageLevel.ABSTAIN: ("I could not recognise enough symptoms to guide you safely, so I will "
                          "not guess. Please describe symptoms in simple words, or better, "
                          "consult a registered doctor / nearest BHU, RHC or hospital OPD."),
}
REFERRAL_UR = {
    TriageLevel.EMERGENCY: "ابھی ریسکیو 1122 یا ایدھی 115 پر کال کریں یا قریبی ہسپتال کی ایمرجنسی جائیں۔",
    TriageLevel.URGENT_SAME_DAY: "آج ہی ڈاکٹر کو دکھائیں — قریبی ہسپتال، بنیادی مرکز صحت یا رجسٹرڈ کلینک۔",
    TriageLevel.ROUTINE: "اگلے چند دنوں میں رجسٹرڈ ڈاکٹر سے معمول کی ملاقات طے کریں۔",
    TriageLevel.SELF_CARE_INFO: "عمومی احتیاطی معلومات نیچے دی گئی ہیں؛ علامات برقرار رہیں یا بگڑیں تو ڈاکٹر کو دکھائیں۔",
    TriageLevel.ABSTAIN: "محفوظ رہنمائی کے لیے کافی علامات سمجھ نہیں آئیں، اس لیے اندازہ نہیں لگاؤں گا۔ رجسٹرڈ ڈاکٹر سے مشورہ کریں۔",
}

NEGATIONS = ["no ", "not ", "without ", "nahi", "نہیں", "نہ "]


@dataclass
class Step:
    name: str
    detail: str
    status: str = "done"  # done | alert | abstain


@dataclass
class Result:
    input_text: str
    language: str                     # "en" | "ur"
    symptoms: list = field(default_factory=list)
    negated_symptoms: list = field(default_factory=list)
    duration_days: float | None = None
    severity: int | None = None       # 1-10 if stated/inferred from words
    temperature_f: float | None = None
    red_flags: list = field(default_factory=list)
    triage: str = TriageLevel.ABSTAIN.value
    guidance: list = field(default_factory=list)
    referral: str = ""
    referral_ur: str = ""
    doctor_questions: list = field(default_factory=list)
    watch_for: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    disclaimer_en: str = DISCLAIMER_EN
    disclaimer_ur: str = DISCLAIMER_UR
    engine: str = "rule-based agent (offline, zero-API) — not a diagnosis"
    latency_ms: float = 0.0

    def to_dict(self): return asdict(self)


def detect_language(text: str) -> str:
    urdu_chars = sum(1 for c in text if "\u0600" <= c <= "\u06FF")
    return "ur" if urdu_chars >= 3 else "en"


def parse_symptoms(text: str):
    """Return (found, negated). Negation window: 18 chars before the alias."""
    t = text.lower()
    found, negated = [], []
    for key, info in SYMPTOMS.items():
        for alias in info["aliases"]:
            idx = t.find(alias.lower())
            if idx == -1:
                continue
            window = t[max(0, idx - 18):idx]
            (negated if any(n in window for n in NEGATIONS) else found).append(key)
            break
    return sorted(set(found)), sorted(set(negated) - set(found))


def parse_duration_days(text: str):
    t = text.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(day|days|din|دن)", t)
    if m: return float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*(week|weeks|hafta|ہفتہ|ہفتے)", t)
    if m: return float(m.group(1)) * 7
    m = re.search(r"(\d+(?:\.\d+)?)\s*(hour|hours|ghanta|ghante|گھنٹے)", t)
    if m: return round(float(m.group(1)) / 24, 2)
    if _has(t, "since yesterday", "kal se", "کل سے"): return 1.0
    return None


def parse_severity(text: str):
    t = text.lower()
    m = re.search(r"\b(10|[1-9])\s*/\s*10\b", t)
    if m: return int(m.group(1))
    if _has(t, "severe", "very bad", "unbearable", "shadeed", "شدید"): return 8
    if _has(t, "moderate", "medium"): return 5
    if _has(t, "mild", "slight", "halka", "ہلکا"): return 3
    return None


def parse_temperature_f(text: str):
    m = re.search(r"\b(9[5-9]|10[0-9]|11[0-2])(?:\.\d+)?\s*(?:°\s*)?[fF]\b", text)
    if m:
        v = re.search(r"\b((?:9[5-9]|10[0-9]|11[0-2])(?:\.\d+)?)", text)
        return float(v.group(1))
    m = re.search(r"\b(3[5-9]|4[0-2])(?:\.\d+)?\s*(?:°\s*)?[cC]\b", text)
    if m:
        v = re.search(r"\b((?:3[5-9]|4[0-2])(?:\.\d+)?)", text)
        return round(float(v.group(1)) * 9 / 5 + 32, 1)
    return None


def check_red_flags(text: str, symptoms) -> list:
    t, s = text.lower(), set(symptoms)
    return [{"id": rid, "label_en": en, "label_ur": ur}
            for rid, en, ur, fn in RED_FLAGS if fn(t, s)]


def decide_triage(symptoms, red_flags, duration_days, severity, temp_f) -> TriageLevel:
    if red_flags:
        return TriageLevel.EMERGENCY
    if not symptoms:
        return TriageLevel.ABSTAIN
    s = set(symptoms)
    # Safety-biased escalation: uncertainty / persistence / severity push UP.
    if temp_f is not None and temp_f >= 103:
        return TriageLevel.URGENT_SAME_DAY
    if severity is not None and severity >= 8:
        return TriageLevel.URGENT_SAME_DAY
    if duration_days is not None and duration_days >= 7:
        return TriageLevel.URGENT_SAME_DAY
    if s & {"vomiting", "diarrhea"} and duration_days is not None and duration_days >= 2:
        return TriageLevel.URGENT_SAME_DAY
    if s & {"abdominal_pain", "urinary", "dizziness", "swelling", "bleeding"}:
        return TriageLevel.ROUTINE if (severity or 0) < 8 else TriageLevel.URGENT_SAME_DAY
    if duration_days is not None and duration_days >= 3:
        return TriageLevel.ROUTINE
    if s <= {"runny_nose", "sore_throat", "cough", "headache", "fatigue", "fever",
             "joint_pain", "back_pain", "rash", "ear_pain", "eye_redness"}:
        return TriageLevel.SELF_CARE_INFO
    return TriageLevel.ROUTINE


def run_agent(text: str) -> Result:
    """Visible 5-step pipeline: parse → triage → red-flag → guidance → referral.

    Internally the red-flag hard stop is evaluated before guidance is built
    and overrides triage, so no later step can soften an emergency.
    """
    start = time.perf_counter()
    text = (text or "").strip()
    r = Result(input_text=text, language=detect_language(text))

    # Step 1 — symptom parse
    r.symptoms, r.negated_symptoms = parse_symptoms(text)
    r.duration_days = parse_duration_days(text)
    r.severity = parse_severity(text)
    r.temperature_f = parse_temperature_f(text)
    names = ", ".join(SYMPTOMS[s]["en"] for s in r.symptoms) or "none recognised"
    r.steps.append(Step("1. Symptom parse",
                        f"Recognised: {names}"
                        + (f" | duration ≈ {r.duration_days} day(s)" if r.duration_days else "")
                        + (f" | severity {r.severity}/10" if r.severity else "")
                        + (f" | temp {r.temperature_f}°F" if r.temperature_f else ""),
                        "done" if r.symptoms else "abstain"))

    # Step 2 — provisional triage (before red-flag override)
    provisional = decide_triage(r.symptoms, [], r.duration_days, r.severity, r.temperature_f)
    r.steps.append(Step("2. Triage", f"Provisional level from symptoms/duration/severity: {provisional.value}"))

    # Step 3 — red-flag hard stop (deterministic, overrides everything)
    r.red_flags = check_red_flags(text, r.symptoms)
    final = decide_triage(r.symptoms, r.red_flags, r.duration_days, r.severity, r.temperature_f)
    r.triage = final.value
    if r.red_flags:
        r.steps.append(Step("3. Red-flag check",
                            "🚨 RED FLAG: " + "; ".join(f["label_en"] for f in r.red_flags)
                            + " → hard-stop escalation to EMERGENCY.", "alert"))
    else:
        r.steps.append(Step("3. Red-flag check", "No red-flag pattern matched. Final level: " + final.value))

    # Step 4 — guidance (general information only)
    if final == TriageLevel.EMERGENCY:
        r.guidance = ["Stop and seek emergency help now — do not wait to see if it improves.",
                      "Keep the person seated/lying safely, loosen tight clothing, and note when symptoms started for the emergency team.",
                      "Bring a list of medicines, allergies and known conditions if available — do not delay leaving to find them."]
    elif final == TriageLevel.ABSTAIN:
        r.guidance = ["Try describing: what symptom, where, since when, severity 1–10, and any fever.",
                      "Example: 'fever and cough for 2 days, severity 5/10'."]
    else:
        seen = []
        for s in r.symptoms:
            for line in GUIDANCE.get(s, []):
                if line not in seen:
                    seen.append(line)
        r.guidance = (seen or []) + DEFAULT_GUIDANCE
    r.watch_for = ["Chest pain/pressure", "Difficulty breathing", "Face droop, arm weakness or slurred speech",
                   "Fainting, confusion or seizure", "Severe bleeding", "High fever with stiff neck",
                   "Symptoms rapidly worsening"]
    r.doctor_questions = ["What could be causing this, and what tests (if any) do I need?",
                          "What warning signs should make me return or go to emergency?",
                          "How long should I wait before following up if it does not improve?",
                          "Are there medicines/foods I should avoid with my current treatment?"]
    r.steps.append(Step("4. Guidance", f"{len(r.guidance)} general-information point(s) prepared "
                                       "(no diagnosis, no medicine/dose recommendation)."))

    # Step 5 — referral
    r.referral, r.referral_ur = REFERRAL[final], REFERRAL_UR[final]
    r.steps.append(Step("5. Referral", r.referral, "alert" if final == TriageLevel.EMERGENCY else "done"))

    r.latency_ms = round((time.perf_counter() - start) * 1000, 3)
    return r


def visit_prep_note(r: Result) -> str:
    """One-page organiser note to take to the doctor (AI as organiser, not exam)."""
    lines = ["MY VISIT PREP NOTE (generated offline — verify before sharing)",
             f"Symptoms: {', '.join(SYMPTOMS[s]['en'] for s in r.symptoms) or '—'}",
             f"Duration: {r.duration_days if r.duration_days is not None else '—'} day(s) | "
             f"Severity: {r.severity if r.severity is not None else '—'}/10 | "
             f"Temperature: {r.temperature_f if r.temperature_f is not None else '—'}°F",
             f"Guidance level: {r.triage} (not a diagnosis)",
             "Medicines I take: ______   Allergies: ______   Known conditions: ______",
             "Questions for the doctor:"] + [f"  - {q}" for q in r.doctor_questions]
    return "\n".join(lines)
