"""Milestone 4 scoring test — runs both signals + fusion on deliberately chosen inputs.

Prints each signal's score SEPARATELY (per the milestone hint) so you can see which
signal is driving — or misbehaving on — any given input.

Usage:
  python test_scoring.py                      # real Groq + stylometry
  PROVENANCE_MOCK=1 python test_scoring.py    # offline LLM stub + real stylometry
"""

from dotenv import load_dotenv

import detection

load_dotenv()

# The milestone's provided starter set, plus two cybersecurity-domain cases.
SAMPLES = {
    "clearly_ai (generic)": (
        "Artificial intelligence represents a transformative paradigm shift in modern "
        "society. It is important to note that while the benefits of AI are numerous, it "
        "is equally essential to consider the ethical implications. Furthermore, "
        "stakeholders across various sectors must collaborate to ensure responsible "
        "deployment."
    ),
    "clearly_human (casual)": (
        "ok so i finally tried that new ramen place downtown and honestly? underwhelming. "
        "the broth was fine but they put WAY too much sodium in it and i was thirsty for "
        "like three hours after. my friend got the spicy version and said it was better. "
        "probably won't go back unless someone drags me there"
    ),
    "borderline (formal human)": (
        "The relationship between monetary policy and asset price inflation has been "
        "extensively studied in the literature. Central banks face a fundamental tension "
        "between their mandate for price stability and the unintended consequences of "
        "prolonged low interest rates on equity and real estate valuations."
    ),
    "borderline (lightly edited AI)": (
        "I've been thinking a lot about remote work lately. There are genuine tradeoffs — "
        "flexibility and no commute on one side, isolation and blurred work-life "
        "boundaries on the other. Studies show productivity varies widely by individual "
        "and role type."
    ),
    "cyber_ai (generic security listicle)": (
        "In today's digital landscape, cybersecurity is more important than ever. It is "
        "important to implement robust security best practices. Furthermore, organizations "
        "should leverage multi-factor authentication and educate employees about phishing. "
        "In conclusion, by following these best practices you can build a robust security "
        "posture and safeguard your valuable digital assets."
    ),
    "cyber_human (practitioner)": (
        "We got paged at 2am: outbound traffic spiking from a build runner. Turns out an "
        "exposed Jenkins instance (CVE-2024-23897) let someone read /etc/passwd and pivot. "
        "I ran sudo netstat -tnp and saw a beacon on 10.0.4.12:4444. Worst part was the "
        "long-lived AWS key sitting in env. Rotated everything, killed the box, grepped "
        "CloudTrail till noon."
    ),
}


def main():
    header = f"{'input':<34} {'p_llm':>6} {'p_style':>8} {'combined':>9} {'attribution':>14} {'conf':>6} {'disagree':>9}"
    print(header)
    print("-" * len(header))
    for name, text in SAMPLES.items():
        style = detection.classify_stylometry(text)
        try:
            llm = detection.classify_llm(text)
            p_llm = llm["p_ai"]
        except detection.GroqUnavailable:
            p_llm = None
        fused = detection.fuse(p_llm, style["p_ai"])
        p_llm_str = f"{p_llm:.3f}" if p_llm is not None else "  n/a"
        print(f"{name:<34} {p_llm_str:>6} {style['p_ai']:>8.3f} "
              f"{fused['p_ai_combined']:>9.3f} {fused['attribution']:>14} "
              f"{fused['confidence']:>6.2f} {str(fused['signals_disagree']):>9}")

    # Per-feature breakdown for the two cyber cases (shows what stylometry "saw").
    print("\nStylometry feature breakdown:")
    for name in ("cyber_ai (generic security listicle)", "cyber_human (practitioner)"):
        f = detection.classify_stylometry(SAMPLES[name])["features"]
        print(f"  {name}:")
        for k, v in f.items():
            print(f"    {k:<18} raw={v['raw']!s:>7}  ai_score={v['ai_score']}")


if __name__ == "__main__":
    main()
