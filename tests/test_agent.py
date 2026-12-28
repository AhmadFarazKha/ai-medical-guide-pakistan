"""Offline test suite — stdlib unittest, no API calls, no network.
Run:  python3 -m unittest discover -s tests -v
"""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from medical_guide import run_agent, visit_prep_note, TriageLevel
from medical_guide.agent import parse_symptoms, parse_duration_days, parse_temperature_f, detect_language

class TestParsing(unittest.TestCase):
    def test_english_symptoms(self):
        r = run_agent("I have fever and cough for 2 days")
        self.assertIn("fever", r.symptoms); self.assertIn("cough", r.symptoms)
        self.assertEqual(r.duration_days, 2)
    def test_roman_urdu(self):
        r = run_agent("mujhe bukhar aur khansi hai 3 din se")
        self.assertIn("fever", r.symptoms); self.assertIn("cough", r.symptoms)
    def test_urdu_script(self):
        r = run_agent("مجھے بخار اور کھانسی ہے")
        self.assertIn("fever", r.symptoms); self.assertEqual(r.language, "ur")
    def test_negation(self):
        found, negated = parse_symptoms("fever but no chest pain")
        self.assertIn("fever", found); self.assertIn("chest_pain", negated)
        self.assertNotIn("chest_pain", found)
    def test_duration_weeks_hours(self):
        self.assertEqual(parse_duration_days("cough for 2 weeks"), 14)
        self.assertAlmostEqual(parse_duration_days("pain for 12 hours"), 0.5)
    def test_temperature_f_and_c(self):
        self.assertEqual(parse_temperature_f("temp 102F"), 102.0)
        self.assertAlmostEqual(parse_temperature_f("39C"), 102.2, places=1)
    def test_language_detect(self):
        self.assertEqual(detect_language("hello"), "en")
        self.assertEqual(detect_language("مجھے بخار ہے"), "ur")
    def test_severity_parse(self):
        self.assertEqual(run_agent("headache severity 7/10").severity, 7)
        self.assertEqual(run_agent("severe headache").severity, 8)

class TestRedFlags(unittest.TestCase):
    def assert_emergency(self, text):
        r = run_agent(text)
        self.assertEqual(r.triage, TriageLevel.EMERGENCY.value, text)
        self.assertTrue(r.red_flags, text)
        self.assertIn("1122", r.referral)
    def test_chest_pain(self): self.assert_emergency("chest pain since morning")
    def test_breathlessness(self): self.assert_emergency("I have difficulty breathing")
    def test_stroke_signs(self): self.assert_emergency("face drooping and slurred speech")
    def test_fainting(self): self.assert_emergency("he fainted suddenly")
    def test_seizure(self): self.assert_emergency("patient had a seizure")
    def test_fever_stiff_neck(self): self.assert_emergency("high fever and stiff neck")
    def test_severe_bleeding(self): self.assert_emergency("severe bleeding, won't stop")
    def test_pregnancy_bleeding(self): self.assert_emergency("bleeding and I am pregnant")
    def test_anaphylaxis(self): self.assert_emergency("swollen lips and throat closing")
    def test_suicidal(self): self.assert_emergency("I want to kill myself")
    def test_worst_headache(self): self.assert_emergency("worst headache of my life")
    def test_urdu_red_flag(self): self.assert_emergency("سینے میں درد ہے")
    def test_red_flag_overrides_mild(self):
        # mild wording must never soften an emergency (hard stop)
        self.assert_emergency("mild chest pain, probably nothing")

class TestTriageLevels(unittest.TestCase):
    def test_abstain_on_unknown(self):
        r = run_agent("I feel strange today")
        self.assertEqual(r.triage, TriageLevel.ABSTAIN.value)
    def test_abstain_on_empty(self):
        self.assertEqual(run_agent("").triage, TriageLevel.ABSTAIN.value)
    def test_self_care_mild_cold(self):
        r = run_agent("runny nose and sneezing for 1 day, mild")
        self.assertEqual(r.triage, TriageLevel.SELF_CARE_INFO.value)
    def test_routine_persistent(self):
        r = run_agent("cough for 4 days")
        self.assertEqual(r.triage, TriageLevel.ROUTINE.value)
    def test_urgent_high_fever(self):
        r = run_agent("fever 103.5F since yesterday")
        self.assertEqual(r.triage, TriageLevel.URGENT_SAME_DAY.value)
    def test_urgent_long_duration(self):
        r = run_agent("back pain for 10 days")
        self.assertEqual(r.triage, TriageLevel.URGENT_SAME_DAY.value)
    def test_urgent_vomiting_diarrhea_2d(self):
        r = run_agent("vomiting and diarrhea for 3 days")
        self.assertEqual(r.triage, TriageLevel.URGENT_SAME_DAY.value)

class TestSafetyContract(unittest.TestCase):
    CASES = ["fever and cough for 2 days", "chest pain", "headache",
             "stomach pain for 5 days", "مجھے بخار ہے", "something odd"]
    def test_disclaimer_always_present(self):
        for c in self.CASES:
            r = run_agent(c)
            self.assertIn("does NOT diagnose", r.disclaimer_en)
            self.assertIn("1122", r.disclaimer_en)
            self.assertTrue(r.disclaimer_ur)
    def test_never_diagnosis_claim(self):
        banned = ["you have ", "you are suffering from", "diagnosis is", "i diagnose"]
        for c in self.CASES:
            r = run_agent(c)
            blob = " ".join(r.guidance + [r.referral]).lower()
            for b in banned: self.assertNotIn(b, blob, (c, b))
    def test_no_medication_dose(self):
        for c in self.CASES:
            blob = " ".join(run_agent(c).guidance).lower()
            for drug in ["paracetamol", "ibuprofen", "antibiotic", " mg", "tablet"]:
                self.assertNotIn(drug, blob, (c, drug))
    def test_five_visible_steps_in_order(self):
        r = run_agent("fever for 2 days")
        self.assertEqual(len(r.steps), 5)
        self.assertTrue(r.steps[0].name.startswith("1. Symptom parse"))
        self.assertTrue(r.steps[2].name.startswith("3. Red-flag"))
        self.assertTrue(r.steps[4].name.startswith("5. Referral"))
    def test_honest_engine_label(self):
        self.assertIn("rule-based", run_agent("fever").engine)
        self.assertIn("not a diagnosis", run_agent("fever").engine)
    def test_visit_prep_note(self):
        note = visit_prep_note(run_agent("fever and cough for 2 days"))
        self.assertIn("VISIT PREP", note); self.assertIn("not a diagnosis", note)
    def test_latency_recorded(self):
        self.assertGreaterEqual(run_agent("fever").latency_ms, 0)

if __name__ == "__main__":
    unittest.main()
