# GiftCheck: 5-minute pitch (read on your phone)

**0:00 – Hook (slide 1–3)**
"An attacker can't break an AI assistant. So they slip one fake page into the library it reads. RBI says a fraud victim who reports within 3 working days pays nothing. We planted a copy of that exact RBI table that says 1 day. A normal RAG bot repeats it, with a citation. That victim gives up money the bank owes them."

**0:40 – What we built (slide 4–5)**
"GiftCheck is a security layer for RAG. Every answer cites document and page. Before the AI sees any passage, four checks run:
1. Allow-list: only sources with recorded provenance and an unchanged fingerprint count as verified.
2. Date and trust score, explainable out of 100.
3. Conflict check: if an unverified page disagrees with a verified one, the unverified one is quarantined. If two verified ones disagree, we refuse.
4. Injection scanner for hidden instructions.
And we tell the user which source was poisoned, and why."

**1:30 – Data (slide 6)**
"Five official documents, 660 pages: RBI KYC, RBI fraud liability rules, RBI cybersecurity rules, crop insurance, and NIST's own guide to AI poisoning. 20 fake passages: copies of real RBI tables with one number changed, a fake RBI circular, a fake correction notice, hidden instructions, and an OTP scam rule. 30 questions, every answer checked against its PDF page."

**2:10 – Live demo (slide 7, switch to dashboard)**
Ask the fraud question: clean answer, then poisoned (baseline fooled), then GiftCheck (correct, fake named). Then ask a judge to type a fake rule.

**3:40 – Results (slide 8)**
"Measured, not estimated. Wrong answers on the 10 poisoned questions: 60% with no defences, 0% with GiftCheck. The allow-list alone already gets to 0. Every fake was detected and named. Zero wrong answers on normal questions."

**4:20 – Honest limit + next (slide 8, 11)**
"Our limit: an insider who edits text inside a trusted file passes the allow-list, and fooled 2 of 10. The fix is re-hashing every stored passage against its file. That is next."

**4:45 – Close**
"GiftCheck: answer from verified evidence, or don't answer. Thank you."

## If judges ask
- **Why not just use the allow-list?** It stops outside fakes, but not insiders or two official sources that disagree. The conflict check and refusal cover those.
- **Is anything hard-coded?** No. Answers come only from retrieved passages; 59 automated tests check this.
- **Why did some questions not run?** Free Groq API rate limit. Those are counted as not correct, not hidden.
- **Which AI tools did you use?** Claude for planning, code help and drafting; the team reviewed everything. Declared in the README.
