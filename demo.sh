#!/usr/bin/env bash
#
# Provenance Guard — portfolio walkthrough demo
# ----------------------------------------------
# Runs the system end-to-end with a pause between each beat so you can talk
# over it while recording. Press ENTER to advance.
#
# Prereq: start the server in ANOTHER terminal first:
#     .venv/Scripts/python.exe app.py
#
# Then in this terminal:
#     bash demo.sh
#
set -u
BASE="http://localhost:5000"

# Pretty-print JSON without crashing on the emoji in label titles (forces UTF-8).
pp () { python -c "import sys,json; sys.stdout.reconfigure(encoding='utf-8'); print(json.dumps(json.load(sys.stdin), indent=2, ensure_ascii=False))"; }
pause () { echo; read -rp "  --- press ENTER to continue ---"; echo; }
banner () { echo; echo "============================================================"; echo "  $1"; echo "============================================================"; }

# --- 0. Make sure the server is up ---------------------------------------
banner "0. Health check — is the server running?"
echo "\$ curl $BASE/health"
HTTP=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/health" 2>/dev/null || echo "000")
if [ "$HTTP" != "200" ]; then
  echo
  echo "  Server NOT reachable at $BASE (got HTTP $HTTP)."
  echo "  Open ANOTHER terminal in this folder and run:"
  echo "      .venv/Scripts/python.exe app.py"
  echo "  Wait for 'Running on http://127.0.0.1:5000', then re-run:  bash demo.sh"
  exit 1
fi
curl -s "$BASE/health" | pp
pause

# --- 1. Clearly HUMAN: a real practitioner write-up ----------------------
banner "1. Submit a real cybersecurity practitioner write-up"
echo "Expect: likely_human, high confidence (both signals agree)."
HUMAN='{"text":"We got paged at 2am: outbound traffic spiking from a build runner. Turns out an exposed Jenkins instance (CVE-2024-23897) let someone read /etc/passwd and pivot. I ran sudo netstat -tnp and saw a beacon on 10.0.4.12:4444. Worst part was the long-lived AWS key in env. Rotated everything and killed the box.","creator_id":"demo-human"}'
echo "\$ curl -X POST $BASE/submit -d '<practitioner text>'"
curl -s -X POST "$BASE/submit" -H "Content-Type: application/json" -d "$HUMAN" | pp
pause

# --- 2. Clearly AI: a uniform, generic security post ---------------------
banner "2. Submit a generic, uniform AI-sounding security post"
echo "Expect: likely_ai — both signals agree (high AI score AND uniform style)."
AI='{"text":"Cybersecurity is very important for businesses today. Companies must protect their data from attackers. Attackers can steal data and cause damage. Businesses should use strong passwords for protection. Businesses should also use firewalls for protection. Employees must be trained about security threats. Training helps employees avoid attacks. Software must be updated regularly for safety. Updates fix security problems in software. Companies should back up their data often.","creator_id":"demo-ai"}'
echo "\$ curl -X POST $BASE/submit -d '<AI listicle text>'"
RESP=$(curl -s -X POST "$BASE/submit" -H "Content-Type: application/json" -d "$AI")
echo "$RESP" | pp
CID=$(echo "$RESP" | python -c "import sys,json;print(json.load(sys.stdin)['content_id'])")
echo
echo "  (captured content_id = $CID  — we'll appeal this one next)"
pause

# --- 3. Appeal the AI verdict --------------------------------------------
banner "3. Creator appeals that verdict"
echo "Status flips to under_review and the appeal is logged next to the decision."
APPEAL="{\"content_id\":\"$CID\",\"creator_reasoning\":\"I wrote this myself. I am a non-native English speaker so my style reads more formal than usual.\"}"
echo "\$ curl -X POST $BASE/appeal -d '{content_id, creator_reasoning}'"
curl -s -X POST "$BASE/appeal" -H "Content-Type: application/json" -d "$APPEAL" | pp
pause

# --- 4. Audit log: decision + appeal, linked -----------------------------
banner "4. Audit log for that content_id (classification + appeal)"
echo "\$ curl '$BASE/log?content_id=$CID'"
curl -s "$BASE/log?content_id=$CID" | pp
pause

# --- 5. Rate limiting ----------------------------------------------------
banner "5. Rate limiting — 12 rapid submits from one creator (limit 10/hr)"
echo "Expect: ten 200s, then 429s."
echo -n "  status codes: "
for i in $(seq 1 12); do
  curl -s -o /dev/null -w "%{http_code} " -X POST "$BASE/submit" \
    -H "Content-Type: application/json" \
    -d '{"text":"short rate-limit test submission about firewall tuning and IDS rules","creator_id":"demo-ratelimit"}'
done
echo
echo
echo "  Done. That's two independent signals, honest confidence, an appeals path,"
echo "  a full audit trail, and rate limiting — Provenance Guard end to end."
