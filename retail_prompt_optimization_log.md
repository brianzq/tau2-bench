# Retail Prompt Optimization Log

## Iteration 0 (baseline)
- Date: 2026-02-25
- Baseline simulation file: `data/simulations/2026-02-24T15:36:04.996591_retail_llm_agent_gpt-5.4-0219-840-1p-int-ev3_user_simulator_gpt-4.1.json`
- Domain: `retail`
- Model: `openai/gpt-5.4-0219-840-1p-int-ev3`
- User simulator: `gpt-4.1`
- Trials: `k=1`
- Score: `88/114 = 0.7719`
- Failed task IDs (26):
  `18 20 27 30 31 32 34 36 41 46 56 61 62 64 72 79 81 82 91 92 97 100 104 107 109 112`

### Baseline failure clusters
- Premature transfer to human even when some requested sub-tasks were in scope.
- Multi-action mapping errors across orders (wrong order targeted for address/item updates).
- Confirmation drift when user changed details mid-flow.
- Over-restrictive interpretation of delivered exchange rules for same-item replacement.
- Missing follow-up communication in a small number of tasks.

## Iteration 1 (policy edit)
- File edited: `data/tau2/domains/retail/policy.md`
- Change type: minimal, generic policy clarification

### Edits made
- Added an `Execution discipline` section to enforce:
  - continue in-scope sub-requests instead of immediate transfer
  - avoid transferring only for unavailable fee/timing info
  - per-write explicit confirmation
  - re-confirmation when user changes details
  - strict action-to-order/item/payment mapping
  - retrieval of stored address/payment details when requested
- Added generic rule that return and exchange are mutually exclusive on the same delivered order once one is submitted.
- Clarified delivered exchange policy: same-item-id replacement is allowed when available (for replacement scenarios).

## Next evaluation
- Run retail on failed-task subset only (26 tasks), compare improvement vs baseline failed subset.

## Iteration 2 (policy edit)
- Date: 2026-02-25
- Motivation: improve remaining DB mismatches from `k=4` run (`2026-02-24T16:14:07.330132...`) where transfer failures were mostly resolved but action-argument mismatches remained.

### Additional edits made
- Added execution rules to:
  - execute all confirmed writes when user confirms a full multi-action bundle in one `yes`
  - anchor pronouns like "that order" to the currently discussed order unless user explicitly expands scope
  - treat "return/cancel everything in an order" as all items in that order
  - explicitly compute and communicate requested numeric totals/refunds
- Added generic variant-selection discipline:
  - preserve existing options unless user explicitly asks to change them
  - when multiple variants satisfy a request, satisfy explicit constraints first, then apply price criterion

### Next evaluation
- Re-run `k=4` on highest-failure tasks: `15 20 34 41 55 59 82 105 109`.

## Iteration 3 (policy edit)
- Date: 2026-02-25
- Motivation: remaining failed trials still included missing `calculate` calls and order-target mismatches immediately before writes.

### Additional edits made
- Added explicit rule to use `calculate` for arithmetic totals/refunds/price differences.
- Added explicit rule to refresh `get_order_details` immediately before each order write action.

### Eval status
- Attempted multiple local reruns (`k=4` subset and `k=1` subset), but runs stalled in model-execution phase in this environment before writing completed simulations.
- Need external rerun to validate Iteration 2/3 deltas.
