# AI branch integration audit

Baseline AI-10 `683eb2b`, GitHub develop `4459339`. For AI preparation refs, the branch column uses the suffix after `feature/ai-models-` except for AI-00. Base means the task delta base. AI-01 contains two commits (`96d760e` and `deea805`), and the others in the table contain one task commit each.

| Task | Branch | Tip | Delta base | Files | Dependency | Tests | Merge | Acceptance evidence still needed |
|---|---|---|---|---:|---|---|---|---|
| AI-00 | `feature/ai-models` | `6b9a39d` | `b85293e` | 1 | Repository / contract draft | Design review | Merged #6 | G0/S0 team acceptance |
| AI-01 | `ai01-prep` | `deea805` | `6b9a39d` | 7 | AI-00 | Covered by cumulative regression | Preparation | G0; shared Python/dependency agreement |
| AI-02 | `ai02-prep` | `00178dc` | `deea805` | 4 | AI-01 | Covered by cumulative regression | Preparation | S0 fixture handoff and canonical mapping |
| AI-03 | `ai03-prep` | `48edc0e` | `00178dc` | 5 | AI-02 | Covered by cumulative regression | Preparation | S0; synthetic RF only |
| AI-04 | `ai04-prep` | `02194ef` | `48edc0e` | 3 | AI-03 | Covered by cumulative regression | Preparation | S0; metric protocol review |
| AI-03/04 hardening | `ai03-ai04-hardening` | `78e41a2` | `02194ef` | 9 | AI-04 | Covered by cumulative regression | Preparation | Review validation/provenance changes |
| AI-07 | `ai07-prep` | `aad202d` | `78e41a2` | 8 | AI-03/04 hardening | Covered by cumulative regression | Preparation | G1/G2; verified schema and Train/Validation tuning |
| AI-07 hardening | `ai07-hardening` | `d345104` | `aad202d` | 4 | AI-07 | Covered by cumulative regression | Preparation | G1/G2; trained provenance and probability checks |
| AI-08 | `ai08-prep` | `780ae0f` | `d345104` | 5 | AI-07 hardening | Covered by cumulative regression | Preparation | G2; fitted transformer and real checkpoint evidence |
| AI-08 hardening | `ai08-hardening` | `172175f` | `780ae0f` | 3 | AI-08 | Covered by cumulative regression | Preparation | G2; checkpoint and dependency review |
| AI-09 | `ai09-prep` | `9dba8af` | `172175f` | 6 | AI-08 hardening | Covered by cumulative regression | Preparation | G2/S0; Normal mapping, FPR budget, min support |
| AI-10 | `ai10-prep` | `683eb2b` | `9dba8af` | 5 | AI-09 | Covered by cumulative regression | Preparation | G2/G3; official Validation and candidate decision |
| AI-05 | — | — | — | — | AI-03 and G1 | No branch evidence | No branch found | Verified input shape and mapping on actual DATA schema |
| AI-06 | — | — | — | — | AI-05 and official DATA splits | No branch evidence | No branch found | RF baseline on approved Train/Validation, configuration and seed |

## Files per task delta

- **AI-00** `docs/ai/AI-00_PROBLEM_DESIGN.md`.
- **AI-01** `docs/ai/AI-01_SKELETON.md`, `src/evaluation/evaluate.py`, `src/models/base.py`, `src/training/train.py`, `src/training/validation.py`, `tests/models/test_ai01.py`, `tests/models/test_ai01_hardening.py`.
- **AI-02** `docs/ai/AI-02_SYNTHETIC_FIXTURE.md`, `tests/models/fixtures/__init__.py`, `tests/models/fixtures/synthetic.py`, `tests/models/test_ai02_fixture.py`.
- **AI-03** `docs/ai/AI-03_RANDOM_FOREST.md`, `src/models/random_forest.py`, `src/training/random_forest.py`, `src/training/train.py`, `tests/models/test_ai03_random_forest.py`.
- **AI-04** `docs/ai/AI-04_EVALUATION.md`, `src/evaluation/classification.py`, `tests/models/test_ai04_classification.py`.
- **AI-03/04 hardening** `docs/ai/AI-03_RANDOM_FOREST.md`, `docs/ai/AI-04_EVALUATION.md`, `src/evaluation/classification.py`, `src/models/random_forest.py`, `src/training/random_forest.py`, `src/training/validation.py`, `tests/models/test_ai03_ai04_hardening.py`, `tests/models/test_ai03_random_forest.py`, `tests/models/test_ai04_classification.py`.
- **AI-07** `docs/ai/AI-07_XGBOOST.md`, `src/evaluation/classification.py`, `src/models/base.py`, `src/models/random_forest.py`, `src/models/xgboost_classifier.py`, `src/training/xgboost_classifier.py`, `tests/models/run_ai07_experiment.py`, `tests/models/test_ai07_xgboost.py`.
- **AI-07 hardening** `src/evaluation/classification.py`, `src/models/xgboost_classifier.py`, `tests/models/test_ai04_classification.py`, `tests/models/test_ai07_xgboost.py`.
- **AI-08** `docs/ai/AI-08_FEEDFORWARD.md`, `src/models/feedforward.py`, `src/training/feedforward.py`, `tests/models/run_ai08_experiment.py`, `tests/models/test_ai08_feedforward.py`.
- **AI-08 hardening** `docs/ai/AI-08_FEEDFORWARD.md`, `src/models/feedforward.py`, `tests/models/test_ai08_feedforward.py`.
- **AI-09** `docs/ai/AI-09_ISOLATION_FOREST.md`, `src/evaluation/anomaly.py`, `src/models/isolation_forest.py`, `src/training/isolation_forest.py`, `tests/models/run_ai09_experiment.py`, `tests/models/test_ai09_isolation_forest.py`.
- **AI-10** `docs/ai/AI-10_SYNTHETIC_COMPARISON.md`, `src/evaluation/anomaly.py`, `src/training/comparison.py`, `tests/models/run_ai10_experiment.py`, `tests/models/test_ai10_comparison.py`.

## Verification and review order

The AI preparation chain is linear after AI-00. All twelve tested `git merge-tree --write-tree origin/develop <tip>` calls exited zero. For AI-10 the synthetic merge tree is `80c7bb6abcc09540af24ae575df5836bcfa916b9`. Develop has 18 commits exclusive of AI-10, and AI-10 has 12 commits exclusive of develop. Git mergeability does not establish runtime interoperability or task acceptance. The cumulative baseline passed 44 tests on Python 3.11.9 and 44 on 3.13.9. This run verifies the cumulative suite only, not independent runs at each historical tip. AI-00 is a design document merged by PR #6.

1. Review AI-01 first, including its hardening commit. Integrate a task-sized PR after the prerequisite G0 agreement. Use the accepted develop head as the base for AI-02, then review the fixture and confirm S0 when all owners have evidence.
2. Review AI-03 and AI-04 with their corresponding hardening changes in reviewable increments. AI-05/06 remain milestones for verified schema and official RF validation. Hold their formal acceptance until DATA hands off the requisite inputs.
3. Review AI-07, AI-08, AI-09 and AI-10 in dependency order. Keep synthetic preparation explicitly labeled and review each delta before the next. Formal training and comparison require G2 and the approved configuration and score protocol. AI-11 is design-only while G2/G3 remain open.
4. Prefer tracking both original and accepted SHAs. If a task is squash-merged, the next original prep branch retains the old commits in its ancestry. Build the next scoped PR from updated develop using only the intended task delta, and compare the resulting diff or patch IDs before opening it. Avoid replaying all earlier preparation commits, and keep the published branches intact. Retest against updated develop dependencies and shared contracts at every step.

APP #10 merged at `e8c3c92`. A separate develop snapshot reproduced event retrieval returning a different route for dot-segment IDs accepted by POST, with a regular ID round-tripping successfully. APP owns that follow-up. DATA #4 remains open. No formal G0/S0/G1/G2/G3/G4 evidence was identified at these refs.
