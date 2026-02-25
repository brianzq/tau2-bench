# Telecom Prompt Optimization Log

## Baseline
- Baseline file: `data/simulations/2026-02-23T23:13:59.842863_telecom_llm_agent_gpt-5.4-0219-840-1p-int-ev3_user_simulator_gpt-4.1.json`
- Result: `97/114` passed, `17/114` failed.

## Final Prompt Delta (vs `c5b2d228d850c59b749b93cf32c4745d3aa53967`)
- Keep `main_policy.md` effectively unchanged (only newline normalization).
- Add compact, generic rules in `tech_support_manual.md`:
  - `toggle_*` actions are state flips (check state first, verify after).
  - If diagnostics identify a fixable missing state, use the specific supported fix tool before escalation.
  - Do not transfer while a fixable blocker remains.
  - For roaming issues, verify both account-side roaming and phone Data Roaming.
  - For MMS, verify roaming layers abroad, resolve basic service blockers first, finish device-side checklist after account-side fixes, and check/handle data overage before transfer.
  - For MMS permissions, treat `check_app_permissions(...)` as authoritative, treat missing `sms`/`storage` as missing, and directly instruct `grant_app_permission(...)` (including repeated-UI-loop cases).

## Validation Highlights
- Full-suite check after tuning (`k=4`):
  - `data/simulations/2026-02-24T09:50:51.885542_telecom_llm_agent_gpt-5.4-0219-840-1p-int-ev3_user_simulator_gpt-4.1.json`
  - `436/456` passed (`95.6%`).
- Tail validation on prior `k=4` failed IDs (18 unique task IDs, `k=1`):
  - `data/simulations/telecom_prompt_iter5_k4fails18_k1.json`
  - `17/18` passed.
- Remaining single-task tail fix (`k=1`):
  - `data/simulations/telecom_prompt_iter6_single_k1.json`
  - `1/1` passed.
- Compact-prompt revalidation on original baseline-failed 17 tasks with `reasoning_effort: xhigh` (`k=1`):
  - `data/simulations/telecom_prompt_compact17_xhigh_k1.json`
  - `17/17` passed.

## Post-Consolidation Recovery (after `2026-02-24T15:32:23.801522...`)
- Full run result to analyze: `445/456` passed (`97.6%`), `11` failed.
- Dominant misses: early transfer after account-side actions, with missing `enable_roaming` / `toggle_roaming` / `grant_app_permission` / `reset_apn_settings`.
- Minimal prompt edits applied to `tech_support_manual.md`:
  - one cross-cutting rule: after account-side fixes, continue device-side checklist before transfer.
  - one service guard: if line resumed but still no service, continue APN/device troubleshooting before transfer.
  - one roaming discovery line: ask if user is abroad when unknown.
  - two short MMS escalation guards: confirm roaming layers for abroad MMS before transfer; check/handle overage before MMS transfer.
- Targeted rerun on those 11 failed task IDs (`xhigh`, `k=1`):
  - `data/simulations/telecom_recover_from_1532_failed11_xhigh_k1.json`
  - `11/11` passed.
