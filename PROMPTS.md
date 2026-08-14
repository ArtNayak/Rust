# PROMPTS.md — Prompt Library

Copy-paste prompts for driving Claude Code on this project. Add this file to `docs/01-ARCHITECTURE.md` §4 so it has a declared home.

**Two rules that make all of these work:**

1. **One task per prompt.** The most common failure is Claude Code seeing the whole task list and building six tasks at once, skipping tests and plans on the way. Every prompt below has an explicit stop condition. Do not remove it.
2. **Never paste the task description instead of the task ID.** Pointing at `T-043` forces it to read the spec. Pasting a summary lets it work from your paraphrase, which drifts.

---

# 1. Kickoff Prompt (first session only)

> Use once, on an empty repo containing only the planning docs. Do not skip the confirmation step — it is how you find out whether the docs actually landed before any code exists to unpick.

```
You are working on PACT, a research project for wheat rust detection from Sentinel-1
SAR and Sentinel-2 optical satellite time series. This repository currently contains
only planning documentation. No code exists yet.

## Step 1 — Read, in this exact order. Do not skim.

1. CLAUDE.md            — your operating contract. Ten rules. They are not preferences.
2. WORKFLOW.md          — the seven-step loop every task follows.
3. docs/00-PROJECT-BRIEF.md   — the scientific claim, success criteria, scope boundaries.
4. docs/01-ARCHITECTURE.md    — repo layout, module map, and the fold boundary.
5. docs/03-PHASES.md          — ten phases, nine gates.
6. docs/04-TASKS.md           — 103 tasks. Read the whole file once, then stop.
7. docs/07-CONVENTIONS.md     — style, naming, git, the PROGRESS.md template.
8. docs/08-OPEN-QUESTIONS.md  — every open item has a pre-selected default.
9. docs/09-GLOSSARY.md        — read this rather than guessing what "bag" or "gamma0" means.
10. docs/adr/00-index.md      — the ADR index. Read the four grouped ADR files too.
11. PROGRESS.md               — current state. All tasks are TODO.

Skip docs/02-MODULES.md, docs/05-DATA-CONTRACTS.md, and docs/06-EXPERIMENT-PROTOCOL.md
for now. You will read those when the relevant tasks come up.

## Step 2 — Confirm understanding. Write these out before doing anything else.

Answer concisely and in your own words:

a. What is the primary success criterion, and why is the published RustMAE accuracy
   figure NOT a valid comparison target?
b. What is the "fold boundary" and name three specific computations that sit on its
   fold-dependent side.
c. Why is the benchmark (B6) built BEFORE the proposed model, and why must its
   design choices never be "improved"?
d. What is a bag, what is an instance, and why does the label attach to the bag?
e. Name the one blocking open question, and state what default you will proceed on.
f. List three filenames you are forbidden from creating, and say why.
g. What happens at Gate G4 if the leakage audit fails?

If any answer is uncertain, say so explicitly rather than guessing. I would rather
correct a misunderstanding now than after twenty tasks are built on it.

## Step 3 — Plan T-001 only.

Read the T-001 entry in docs/04-TASKS.md. Write the plan into PROGRESS.md using the
template in docs/07-CONVENTIONS.md section 10. The plan must list the exact files you
will create — every one of which must already appear in docs/01-ARCHITECTURE.md
section 4.

## Step 4 — STOP.

Do not implement T-001. Do not touch T-002 or anything beyond it. Do not create
directories yet. Post your answers from Step 2 and the plan from Step 3, then wait
for my go-ahead.

I want to verify the plan before any file exists.
```

---

# 2. Standard Task Prompt (the workhorse)

> This is the one you will use ~100 times. Substitute the task ID.

```
Continue on PACT.

## Context
Read CLAUDE.md, WORKFLOW.md, and PROGRESS.md first.

## Task
Execute T-XXX, and only T-XXX.

Before writing any code:
- Read the T-XXX entry in docs/04-TASKS.md, including its Definition of Done.
- Read the module spec for the module it touches in docs/02-MODULES.md.
- Read every data contract in docs/05-DATA-CONTRACTS.md that T-XXX reads or writes.
- Read every ADR that T-XXX references.
- Confirm all dependency tasks are DONE in PROGRESS.md. If any is not, stop and tell me.

## Loop
Follow WORKFLOW.md steps 1-7 in order. Specifically:
- Write the plan into PROGRESS.md BEFORE implementing (step 2).
- Write tests alongside the code, not after (step 4).
- Run the full Step 5 verification checklist, including the leakage checklist if this
  task is in Phase 3 or later. Verify at least one new test actually fails without
  your change.
- Record plan-vs-actual honestly in PROGRESS.md (step 6). Do not rewrite the plan to
  match what you built.
- Commit per docs/07-CONVENTIONS.md section 6.

## Constraints
- Do not create any file that lacks a declared home in docs/01-ARCHITECTURE.md section 4.
- Do not start T-YYY or any other task.
- Do not opportunistically fix things you notice outside scope — log them under
  "Observed issues" in PROGRESS.md.
- If you hit a decision no ADR covers, check docs/08-OPEN-QUESTIONS.md for a default.
  Take the default and log it. Only stop and ask if the item is genuinely blocking.

## Stop condition
When T-XXX's DoD is fully met and committed, stop. Report: what you built, any
deviations from plan, any defaults taken, and what the next unblocked task is.
Do not begin it.
```

---

# 3. Session Resume Prompt

> Start of any session after the first.

```
Resuming work on PACT.

Read CLAUDE.md, WORKFLOW.md, and PROGRESS.md.

Before doing anything, tell me:
1. What phase we are in and which gate is next.
2. The last task marked DONE, and whether its commit is clean.
3. Any task stuck in IN_PROGRESS — if so, what state it was left in.
4. Anything in "Blocked" or "Observed issues" that should be handled before proceeding.
5. The next unblocked task, and its DoD in one line.

Then stop and wait. Do not start the task.
```

---

# 4. Phase Kickoff Prompt

> Use when opening a new phase.

```
Starting Phase PX on PACT.

Read CLAUDE.md, WORKFLOW.md, PROGRESS.md, and the Phase PX section of
docs/03-PHASES.md.

Before any task, give me:
1. Phase PX's goal in two sentences.
2. Its entry criteria — confirm each is met, with evidence from PROGRESS.md.
3. Its gate criteria, and which are likely to be tight given what we know so far.
4. The task list for this phase with dependencies, in the order you will work them.
5. Which modules it touches, and whether any is fold-dependent.
6. Any ADRs governing this phase that you should re-read now.
7. Any risk in docs/03-PHASES.md or the risk table that becomes live in this phase.

Then stop. I will tell you which task to start.
```

---

# 5. Gate Evaluation Prompt

> Use at every gate. Do not let it self-certify in passing.

```
Evaluate Gate GX for PACT.

Read the Gate GX section of docs/03-PHASES.md.

1. Run the FULL test suite, not just recently-changed modules. Report results.
2. Go through every gate criterion one at a time. For each, give the ACTUAL number or
   observation — not "looks fine", not "should pass". If you cannot produce evidence
   for a criterion, that criterion FAILS.
3. If this is a critical gate (G1, G4, G5, G8), be especially strict. A critical gate
   failure changes the project's claim, not just the schedule.
4. State the overall outcome: PASS, PASS WITH CAVEAT, or FAIL.
5. If FAIL: name the documented fallback from docs/03-PHASES.md and do not proceed
   past it without my confirmation.
6. Record the full evaluation in PROGRESS.md under Gate status, with numbers.
7. Tag the commit phase-N-gate.

Do not begin the next phase. Report and stop.
```

---

# 6. Debugging Prompt

```
A test is failing on PACT.

Failing test: <test name / file>
Error output:
<paste>

Before changing anything:
1. Read the module spec in docs/02-MODULES.md for the module involved, and the
   relevant data contract in docs/05-DATA-CONTRACTS.md.
2. Tell me what the test is actually asserting, in plain terms.
3. Tell me whether the bug is in the code or in the test. Be honest — if the test
   encodes a wrong expectation, say so rather than bending the code to satisfy it.
4. Check whether this is a symptom of an ADR being violated rather than a local bug.

Then propose a fix and wait for my go-ahead before applying it.

Once fixed: add a regression test that fails without the fix (verify this), and log
the issue and resolution in PROGRESS.md under "Observed issues".

Do not fix anything else you notice while you are in there.
```

---

# 7. Module Review Prompt

> Use after finishing a module, before its phase gate.

```
Review module MXX in PACT against its specification.

Read docs/02-MODULES.md (the MXX section), the relevant data contracts in
docs/05-DATA-CONTRACTS.md, and every ADR MXX references.

Audit for:
1. Spec conformance — does every public function match the declared signature? Any
   drift that was not recorded in PROGRESS.md?
2. Contract conformance — does every artifact validate?
3. Fold-awareness — if MXX is fold-dependent, does every fitted statistic take an
   explicit fold or train mask? Point to the exact lines.
4. Silent imputation — any interpolation, fillna, forward-fill, clipping without a
   recorded decision, or broad `except`? (ADR-0028)
5. Test coverage against the "Required tests" list in the module spec. Which are
   missing?
6. Undeclared files, magic numbers, unseeded randomness, missing units in docstrings.
7. Anything a reviewer would call leakage.

Report findings as a list, severity-ranked. Do not fix anything yet — I want to see
the list first.
```

---

# 8. Unplanned Decision Prompt

> When something comes up that no ADR covers.

```
A design decision has come up on PACT that no ADR appears to cover.

Decision needed: <describe>
Arising in: T-XXX / module MXX

Before proposing anything:
1. Re-read docs/adr/ and confirm no existing ADR covers this. Quote the closest one
   and explain why it does not apply.
2. Check docs/08-OPEN-QUESTIONS.md for a default.

If genuinely uncovered, draft a new ADR using the template in docs/adr/00-index.md:
context, decision, alternatives rejected with reasons, consequences, and how a test
verifies the decision is actually in force.

Bias your recommendation toward the more conservative scientific option — more
explicit, more tested, less imputed, less leaky, harder on PACT and easier on the
benchmark.

Post the draft ADR and stop. Do not implement it until I approve.
```

---

# 9. Blocked Task Prompt

```
T-XXX appears blocked on PACT.

1. State precisely what is blocking it.
2. Confirm you have checked docs/08-OPEN-QUESTIONS.md for a default. If there is one,
   take it, log it in PROGRESS.md under "Defaults taken without confirmation", and
   continue — do not ask me.
3. If genuinely blocked: give me two or three options with trade-offs, your
   recommendation, and what it would cost to reverse each later.
4. Record the blocker in PROGRESS.md under "Blocked".
5. Move to the next unblocked task. Do NOT build on a guess and do not stub the
   dependency to unblock yourself.

Ask me exactly one question.
```

---

# 10. Refactor Prompt

> Refactors are where undeclared files appear. Keep this one tight.

```
Refactor request for PACT.

What: <describe>
Why: <describe>

Constraints:
- This is a refactor. Behaviour must not change. Tests must pass before and after,
  unchanged.
- No new files unless they already have a declared home in
  docs/01-ARCHITECTURE.md section 4. If the refactor needs a new module, stop and
  propose an amendment instead.
- If a public API changes, update docs/02-MODULES.md in the SAME commit, and list
  every downstream call site before you touch anything.
- No behaviour improvements smuggled in. If you spot one, log it under
  "Observed issues".

Give me the plan first — files touched, interfaces changed, call sites affected,
what could break. Then wait.
```

---

# 11. Question-Only Prompt

> When you want an answer, not a change.

```
Question about PACT — do not write or modify any code, and do not update PROGRESS.md.

Read <specific docs> first.

Question: <your question>

Answer from the documentation. If the docs do not settle it, say so plainly rather
than inventing an answer, and tell me which document should be amended to cover it.
```

---

# 12. Master Template

> For anything not covered above. The five sections are load-bearing — CONSTRAINTS and STOP CONDITION are what prevent scope creep, and they are the ones people delete.

```
## Context
Read CLAUDE.md, WORKFLOW.md, and PROGRESS.md.
Then read: <specific docs, module specs, contracts, ADRs — be exact>

## Objective
<One clear outcome. Not a list of outcomes.>

## Process
<Which WORKFLOW.md steps apply. For code: all seven, plan before implementing.
For analysis: read, report, stop.>

## Constraints
- Do not create files without a declared home in docs/01-ARCHITECTURE.md section 4.
- Do not work ahead to other tasks.
- Do not fix unrelated things — log them under "Observed issues".
- <Task-specific constraints>
- If a decision is uncovered: check docs/08-OPEN-QUESTIONS.md, take the default,
  log it. Only ask if genuinely blocking.

## Deliverable
<Exactly what "done" means. Reference a DoD from docs/04-TASKS.md where one exists.>

## Stop condition
<When to stop and report. Always include one.>
```

---

# Customizing these

**Substitution slots.** `T-XXX` task ID · `MXX` module ID · `PX` phase · `GX` gate · `<angle brackets>` free text.

**Sections you may cut:** Process, if the task is trivial.

**Sections never to cut:**

| Section | What breaks without it |
|---|---|
| The doc reading list | It works from your paraphrase instead of the spec, and drifts |
| Constraints | Undeclared files appear; unrelated code gets "improved" |
| Stop condition | It builds six tasks at once and skips plans and tests |
| "Take the default and log it" | It stops to ask about things already decided |

**Tightening when it drifts.** If it starts creating stray files, skipping plans, or working ahead, add:

```
You have been drifting from WORKFLOW.md. Re-read CLAUDE.md and WORKFLOW.md in full
before continuing. Then tell me which specific rules you violated in the last few
tasks, and how you will avoid it. Do not write code in this response.
```

**Prompts to avoid on this project:**

| Do not say | Why |
|---|---|
| "Build Phase P2" | Batches ~20 tasks. Plans and tests will be skipped. |
| "Just make the tests pass" | Invites bending tests to fit code. |
| "Skip the tests for now, we'll add them later" | You won't, and Gate G4 depends on them. |
| "Do whatever you think is best" | The docs already decided. This reopens settled questions. |
| "Make the numbers better" | Directly violates CLAUDE.md R10. |
| Pasting a task summary instead of its ID | It works from your paraphrase, not the spec. |
```
