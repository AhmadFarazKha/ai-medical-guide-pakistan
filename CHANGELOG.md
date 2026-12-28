# Changelog

## [2.0.0] — 2026-12-25
Merged `ai-medical-guide-pakistan` + `ai-medical-chatbot` into one agentic,
safety-first system. Local build only — not uploaded anywhere.

### Added
- Visible 5-step agent pipeline: symptom parse → triage → red-flag check →
  guidance → referral (Python API, demo, and web UI all show the steps).
- Deterministic red-flag hard stop (11 patterns): cardiac, breathing, stroke
  signs, severe bleeding, fainting/confusion, seizure, fever + stiff neck,
  anaphylaxis, self-harm, pregnancy bleeding, worst-ever headache.
- Finite triage levels: EMERGENCY / URGENT_SAME_DAY / ROUTINE /
  SELF_CARE_INFO / ABSTAIN, with safety-biased escalation.
- Trilingual symptom parsing: English, Roman Urdu, Urdu script; negation
  handling; duration, severity 1–10, and temperature (°F/°C) extraction.
- Pakistan-aware referral (Rescue 1122, Edhi 115, ER, BHU/RHC, GP) in
  English + Urdu; visit-prep note generator; doctor questions; watch-for list.
- Single-file offline `index.html` web UI (multi-color, animated pipeline,
  emergency banner, copy/print note) — zero CDN, zero API.
- `demo.py` with measured numbers; 35-test offline unittest suite.

### Safety
- Never a diagnosis claim; never medicine/dose advice — both test-enforced.
- Medical disclaimer (EN + UR) on every result; honest "rule-based agent"
  labelling everywhere. ABSTAIN instead of guessing.

### Measured
- 14/14 labelled scenarios, 5/5 demo red flags escalated, 35/35 tests pass,
  ~0.16 ms/case, ~20k cases/sec, $0 API cost.

## [1.x] — earlier
- `ai-medical-guide-pakistan` and `ai-medical-chatbot`: original separate
  projects (superseded by this merge).
