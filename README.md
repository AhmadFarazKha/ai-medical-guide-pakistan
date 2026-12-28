# 🩺 Medical Guide AI — Offline Triage Guidance Agent (Urdu / English)

> **Merged & upgraded** from Ahmad Faraz Khan's earlier `ai-medical-guide-pakistan` +
> `ai-medical-chatbot` into one agentic, safety-first system.
>
> ⚠️ **Medical disclaimer:** This tool gives general health information and
> care-seeking guidance only. It does **NOT** diagnose, treat, or replace a
> qualified doctor who can examine you. In an emergency in Pakistan call
> **Rescue 1122** or **Edhi 115**, or go to the nearest hospital emergency.
> طبی انتباہ: یہ ٹول صرف عمومی معلومات اور رہنمائی دیتا ہے، تشخیص یا علاج نہیں کرتا۔

## Why this design (2025–26 research, honestly applied)

Recent safety work on medical triage agents converges on hard lessons:
consumer chatbots under-triage emergencies, sound confident while wrong, and
cannot examine a patient. The safe architecture separates **observation →
inference → deterministic control → evaluation**: a model may *propose*, but
only fixed rules may *authorize* a clinically meaningful action, red-flag hard
stops must run before any generative step, and **abstention is a feature**.

So this project is deliberately **not an LLM chatbot**:

| Decision | Reason |
|---|---|
| Deterministic rule-based agent, honestly labelled | Auditable; no hallucinated diagnosis/dose; same input → same output |
| Red-flag hard stop overrides everything | "Mild chest pain, probably nothing" still escalates — wording can't talk it down |
| Finite action set (5 triage levels) | No free-form medical advice generation |
| ABSTAIN on unrecognised input | Guessing reassurance is the dangerous failure mode |
| Safety-biased escalation | Severity/duration/fever/uncertainty push the level **up**, never down |
| AI as organiser, not exam | Produces a visit-prep note + doctor questions to take to a clinician |
| Offline-first, zero-API, stdlib only | Works with no key, no cost, no health data leaving the device |

## The visible agent pipeline

Every run shows all five steps (CLI, Python API and web UI):

```
1. Symptom parse   English / Roman Urdu / اردو script, negation ("no chest pain"),
                   duration, severity 1–10, temperature °F/°C
2. Triage          provisional level: EMERGENCY / URGENT_SAME_DAY / ROUTINE /
                   SELF_CARE_INFO / ABSTAIN
3. Red-flag check  deterministic hard stop — cardiac, breathing, stroke signs,
                   severe bleeding, fainting/confusion, seizure, fever+stiff neck,
                   anaphylaxis, self-harm, pregnancy bleeding, worst-ever headache
4. Guidance        general information only — never a diagnosis, never a
                   medicine or dose recommendation
5. Referral        Pakistan-aware: Rescue 1122 / Edhi 115 / ER / BHU / RHC / GP
                   (English + Urdu)
```

## Quick start

```bash
python3 demo.py                              # measured demo, no install needed
python3 -m unittest discover -s tests -v     # 35 offline tests
open index.html                              # single-file offline web UI (no CDN)
```

```python
from medical_guide import run_agent, visit_prep_note

r = run_agent("mujhe bukhar aur khansi hai 2 din se")   # Roman Urdu works
r = run_agent("مجھے بخار اور کھانسی ہے")                  # Urdu script works
r = run_agent("chest pain since morning")               # → EMERGENCY, call 1122
print(r.triage, r.symptoms, r.red_flags)
for step in r.steps: print(step.name, "—", step.detail)
print(visit_prep_note(r))                               # note for your doctor
```

## Measured results (real run, this machine)

```
Scenario accuracy      : 14/14 = 100.0%   (hand-labelled safety scenarios)
Red-flag recall        : 5/5 emergencies escalated in demo set
                         (+ 13 dedicated red-flag unit tests, incl. Urdu)
Mean latency / case    : 0.162 ms
Throughput             : 20,469 cases/sec (2,000 runs)
Tests                  : 35 passed, 0 failed (stdlib unittest, offline)
API calls / cost       : 0 / $0
```

These measure **engineering behaviour on labelled scenarios**, not clinical
accuracy. This system has **not** been clinically validated and must not be
presented as a medical device.

## Safety contract (enforced by tests)

1. Never claims a diagnosis (`test_never_diagnosis_claim`).
2. Never recommends a medicine/dose (`test_no_medication_dose`).
3. Red flags always escalate, even with minimising wording
   (`test_red_flag_overrides_mild`).
4. Unknown/empty input → ABSTAIN, never reassurance.
5. Disclaimer (EN + UR, with 1122) on every single result.
6. Honest engine label on every result: *"rule-based agent (offline,
   zero-API) — not a diagnosis"*.

## Project structure

```
medical-guide-ai/
├── index.html               # single-file offline web UI (JS port of the agent)
├── demo.py                  # measured scenarios + latency/throughput
├── medical_guide/
│   ├── __init__.py
│   └── agent.py             # parser, red-flag engine, triage, guidance, referral
├── tests/test_agent.py      # 35 tests: parsing, red flags, triage, safety contract
├── CHANGELOG.md
└── requirements.txt         # intentionally empty — Python 3.10+ stdlib only
```

## Roadmap (only with clinical review)

- Clinician-reviewed symptom/rule expansion + paediatric & pregnancy pathways
- Optional local-LLM *parser* (typed facts only) behind the same deterministic
  control layer — the rules, not the model, keep authority
- Voice input in Urdu; printable referral slip; BHU/RHC directory per district

## Author

**Ahmad Faraz Khan** — Senior Full-Stack AI Engineer, Islamabad.
Portfolio: https://muse.ai/s/ahmad-faraz-khan-portfolio-pxt6xgoxlxvvpuxt/y4LFxt_B8xZjQYj89ACbJTnAClhOd8dqZxLrrdzhf0Q
