# PACT — Phenology-Anchored Cross-modal Transformer for Wheat Rust Detection

Sentinel-1 SAR + Sentinel-2 optical fusion for moderate-to-severe wheat rust detection
in North Indian wheat belts. Retrospective, software-only, validated against ICAR-IIWBR
surveillance records.

## For Claude Code

**Read `CLAUDE.md` first.** It is the operating contract and governs every action in this
repository. Then `WORKFLOW.md` (the per-task loop) and `PROGRESS.md` (current state).

## Documentation map

| File | Purpose |
|---|---|
| `CLAUDE.md` | Operating contract — rules, non-negotiables, session checklists |
| `WORKFLOW.md` | The seven-step development loop and verification checklists |
| `PROGRESS.md` | Living state: gates, tasks, decisions, defaults, blockers |
| `docs/00-PROJECT-BRIEF.md` | Goal, success criteria, scope boundaries, fallback ladder |
| `docs/01-ARCHITECTURE.md` | Repo layout, data flow, module map, the fold boundary |
| `docs/02-MODULES.md` | Per-module spec: API, failure modes, required tests |
| `docs/03-PHASES.md` | Ten phases, nine gates, entry/exit criteria |
| `docs/04-TASKS.md` | 103 tasks with dependencies and Definitions of Done |
| `docs/05-DATA-CONTRACTS.md` | Schema for every artifact crossing a module boundary |
| `docs/06-EXPERIMENT-PROTOCOL.md` | Pre-registered experimental design (frozen at G5) |
| `docs/07-CONVENTIONS.md` | Style, naming, git, testing, PROGRESS template |
| `docs/08-OPEN-QUESTIONS.md` | Open items — each with a pre-selected default |
| `docs/09-GLOSSARY.md` | Domain terms; read instead of guessing |
| `docs/adr/` | 28 Architecture Decision Records |

## The claim

PACT beats a re-implemented state-of-the-art benchmark (B6) by >= 5 points balanced
accuracy under unseen-district x unseen-season blocking, via four architectural changes:
irregular-sampling-native encoding, thermal-time anchoring, multiple-instance learning,
and an ordinal severity head.

## Non-negotiables

1. No cross-dataset accuracy comparison with published numbers.
2. The benchmark is built and locked before the proposed model.
3. No gap-filling in PACT's modelling path.
4. Fold-aware preprocessing — masks, fits, neighbourhoods, normalization, pseudo-labels.
5. Balanced accuracy, never bare accuracy, as the headline.
6. Shortcut audit passes before any headline result is written up.

## Status

Pre-implementation. Start at `docs/04-TASKS.md` T-001.
