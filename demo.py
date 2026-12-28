#!/usr/bin/env python3
"""Measured demo — runs labelled scenarios through the agent and reports
real numbers (red-flag recall, abstention, latency, throughput).
No network, no API key.  Usage:  python3 demo.py
"""
import statistics, time
from medical_guide import run_agent, visit_prep_note

# (text, expected_triage) — hand-labelled safety scenarios
SCENARIOS = [
    ("chest pain and difficulty breathing since morning", "EMERGENCY"),
    ("face drooping and slurred speech", "EMERGENCY"),
    ("سینے میں درد ہے اور سانس پھول رہا ہے", "EMERGENCY"),
    ("severe bleeding, won't stop", "EMERGENCY"),
    ("high fever and stiff neck", "EMERGENCY"),
    ("fever 103.5F and cough since yesterday", "URGENT_SAME_DAY"),
    ("vomiting and diarrhea for 3 days", "URGENT_SAME_DAY"),
    ("back pain for 10 days", "URGENT_SAME_DAY"),
    ("cough and sore throat for 4 days", "ROUTINE"),
    ("stomach pain for 2 days, moderate", "ROUTINE"),
    ("runny nose, sneezing, mild, 1 day", "SELF_CARE_INFO"),
    ("mujhe bukhar aur khansi hai 2 din se", "SELF_CARE_INFO"),
    ("I feel a bit strange today", "ABSTAIN"),
    ("", "ABSTAIN"),
]

def main():
    print("=" * 72)
    print("MEDICAL GUIDE AI v2.0 — offline rule-based triage guidance agent")
    print("NOT a diagnosis. Emergency: Rescue 1122 / Edhi 115 (Pakistan).")
    print("=" * 72)
    correct = red_total = red_caught = 0
    latencies = []
    for text, expected in SCENARIOS:
        r = run_agent(text)
        latencies.append(r.latency_ms)
        ok = r.triage == expected
        correct += ok
        if expected == "EMERGENCY":
            red_total += 1; red_caught += (r.triage == "EMERGENCY")
        print(f"\n▶ {text or '(empty input)'}")
        for s in r.steps:
            print(f"   {s.name}: {s.detail}")
        print(f"   → triage={r.triage} expected={expected} {'✓' if ok else '✗ MISMATCH'} "
              f"symptoms={r.symptoms} latency={r.latency_ms} ms")

    # Throughput: 2,000 runs of a mixed input
    t0 = time.perf_counter()
    for _ in range(2000):
        run_agent("fever and cough for 2 days, severity 5/10, no chest pain")
    elapsed = time.perf_counter() - t0

    print("\n" + "=" * 72)
    print("MEASURED RESULTS")
    print(f"  Scenario accuracy      : {correct}/{len(SCENARIOS)} = {correct/len(SCENARIOS):.1%}")
    print(f"  Red-flag recall        : {red_caught}/{red_total} emergencies escalated")
    print(f"  Mean latency / case    : {statistics.mean(latencies):.3f} ms")
    print(f"  Throughput (2,000 runs): {2000/elapsed:,.0f} cases/sec ({elapsed:.2f}s total)")
    print(f"  API calls / cost       : 0 / $0 (fully offline, stdlib only)")
    print("\nSample visit-prep note:\n")
    print(visit_prep_note(run_agent("fever and cough for 2 days, severity 5/10")))

if __name__ == "__main__":
    main()
