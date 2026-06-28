"""Standalone test of Signal 1 (the Groq LLM classifier) — run BEFORE trusting the endpoint.

Calls detection.classify_llm() directly on three cybersecurity-style inputs and prints the
score so you can sanity-check the ordering:
  - an obviously-AI generic listicle    -> expect higher p_ai
  - a real practitioner write-up        -> expect lower p_ai
  - a borderline post                   -> expect somewhere in between

Usage:
  python test_signal.py            # uses real Groq (needs GROQ_API_KEY in .env)
  PROVENANCE_MOCK=1 python test_signal.py   # offline deterministic stub
"""

from dotenv import load_dotenv

import detection

load_dotenv()

SAMPLES = {
    "obvious_ai_listicle": (
        "In today's digital landscape, cybersecurity is more important than ever. "
        "It is important to implement robust security best practices to protect your "
        "organization. Furthermore, organizations should leverage multi-factor "
        "authentication, regularly update their software, and educate employees about "
        "phishing. In conclusion, by following these best practices, you can build a "
        "robust security posture and safeguard your valuable digital assets against "
        "evolving threats. Security is everyone's responsibility, and a proactive "
        "approach is the key to staying ahead of malicious actors in this ever-changing "
        "environment."
    ),
    "real_practitioner": (
        "We got paged at 2am: outbound traffic spiking from a build runner. Turns out "
        "an exposed Jenkins instance (CVE-2024-23897) let someone read /etc/passwd and "
        "pivot. I ran `sudo netstat -tnp` and saw a beacon to a sketchy IP on :4444. "
        "Honestly the worst part wasn't the RCE — it was that the runner had a long-lived "
        "AWS key in env. Rotated everything, killed the box, and spent the rest of the "
        "morning grepping CloudTrail. Lesson: ephemeral creds or bust."
    ),
    "borderline": (
        "Phishing remains one of the most common attack vectors. Last quarter our team "
        "saw a noticeable uptick in credential-harvesting pages cloning our SSO portal. "
        "We rolled out FIDO2 keys for admins and tightened our email filtering rules. "
        "It helped, though attackers adapted within weeks by switching to consent "
        "phishing against OAuth apps. Defense is a moving target and you have to keep "
        "iterating on your controls."
    ),
}


def main():
    for name, text in SAMPLES.items():
        result = detection.classify_llm(text)
        print(f"\n=== {name} ===")
        print(f"  p_ai (calibrated): {result['p_ai']}")
        print(f"  raw_p_ai         : {result.get('raw_p_ai')}")
        print(f"  attribution      : {detection.decide_attribution(result['p_ai'])}")
        print(f"  confidence       : {detection.compute_confidence(result['p_ai'])}")
        print(f"  rationale        : {result.get('rationale')}")


if __name__ == "__main__":
    main()
