# NotebookLM Source-Grounded Policy Research Workflow

Google NotebookLM reduces legal hallucination because answers stay grounded exclusively in uploaded sources with clickable inline citations. Use this workflow in Stage 0 of `lawyer-policymaker`.

---

## Option A: Local NotebookLM CLI / MCP (when installed)

Before running external commands, check whether a local NotebookLM tool is present:

```sh
which nlm notebooklm 2>/dev/null || true
python3 -m notebooklm --help 2>/dev/null || true
```

- When installed and already authenticated, query the user's policy notebook read-only with narrow, source-tied questions (for example: *"List every clause in our uploaded privacy draft that mentions external AI vendors, with exact quoted passages"*).
- Never attempt interactive browser OAuth on headless remote hosts. If no CLI/MCP is installed or authentication is missing, fall back smoothly to **Option B**.

## Option B: Citation-Locked NotebookLM Source Pack (default fallback)

Create a `notebooklm-sources/` directory in the user's workspace or policy pack with three focused Markdown documents ready for direct upload to [Google NotebookLM](https://notebooklm.google.com/):

1. **`01-product-and-data-architecture.md`**
   - Product scope, target customer persona, pricing/credit mechanics.
   - Verified code/website inventory: client-side vs. server-side processing, browser storage/cookies, DB tables, logs, deletion flows, and external sub-processors.
   - Cite exact source URLs or repository file paths for every factual statement.
2. **`02-regulatory-and-pre-policy-obligations.md`**
   - Jurisdiction-specific primary statutes vs. secondary commentary (labeled distinctly).
   - Tailored 7-pillar pre-policy checklist and `[VERIFY BEFORE PUBLISH]` ledger.
3. **`03-existing-policies-and-deltas.md`**
   - Baseline snapshot of current published policies (with `Last updated` dates).
   - Exact delta table between the current stage (e.g., pilot/beta) and target stage (e.g., public launch or enterprise B2B).

---

## 5 Mandatory Citation-Verification Checks

A fluent NotebookLM answer (or web summary) is **not** automatically authoritative law. Before relying on any extracted rule in a Boardroom Brief, verify all five conditions:

| Check | What to Confirm | Failure Example |
| --- | --- | --- |
| **1. Passage** | Exact quoted wording and section/URL match the source | Citation points to unrelated text or wrong page |
| **2. Support** | Quoted wording actually establishes the mandatory rule | General blog commentary treated as statutory law |
| **3. Status** | Effective date, amendments, and current force | Draft bill or superseded rule treated as active |
| **4. Completeness** | Exceptions, phase-in dates, and carve-outs are included | Answer omits SME/age-eligibility/statutory-retention exceptions |
| **5. Authority** | Primary statute/regulator notice vs. lawyer commentary | Mixing multiple jurisdictions without labeling |

Separate every NotebookLM research step into five explicit phases: **Extract → Classify → Compare → Verify → Conclude**. Record unknowns openly as `[VERIFY BEFORE PUBLISH]`.
