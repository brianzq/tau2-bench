# Telecom Prompt Optimization Log

## Iteration 1 (starting from provided k=1 run)

- Baseline run file: `data/simulations/2026-02-23T23:13:59.842863_telecom_llm_agent_gpt-5.4-0219-840-1p-int-ev3_user_simulator_gpt-4.1.json`
- Baseline result: `97/114` passed, `17/114` failed

### Failure pattern summary (from reward diagnostics + message traces)

- Dominant misses were roaming-related in abroad scenarios:
  - missing `enable_roaming` (account-side line roaming)
  - missing `toggle_roaming` (device-side Data Roaming)
- Multiple failures involved MMS app permissions not being granted (especially single missing `sms` or `storage` permission).
- One mobile-data failure showed a broader issue with `toggle_*` tool semantics:
  - agent treated `toggle_roaming()` like a setter ("turn ON"), which flipped a correct setting OFF.
  - follow-up checks were not consistently used to verify final device state.

### Prompt changes planned for Iteration 1

- Add generic rule: `toggle_*` actions are toggles, not setters; check state first and verify after toggling.
- Strengthen roaming guidance: for users abroad with mobile data/MMS issues, verify both line roaming (account) and phone Data Roaming setting.
- Clarify MMS app-permissions troubleshooting: grant whichever of `storage` / `sms` is missing (not only when both are missing).

### Iteration 1 subset result (`17` previously failed tasks, `k=1`, serial rerun)

- Result: `14/17` passed (improved from `0/17`)
- Remaining failures (`3`) were all MMS:
  - `break_app_sms_permission` variants where the agent observed missing SMS permission but did not use the permission-grant tool before transfer
  - one mixed MMS+data-overage case where the agent refueled data, saw MMS still failing, and transferred too early without completing the standard MMS device-side checklist

### Prompt changes planned for Iteration 2

- Add explicit “do not transfer early after account-side fixes” guidance for MMS/mobile-data cases; complete the standard MMS checklist first if MMS still fails.
- Make the missing-permission action explicit with the exact tool call (`grant_app_permission`) after `check_app_permissions()` reveals a missing permission.

### Iteration 2 subset result (`3` tasks, `k=1`, serial rerun)

- Result: `0/3` passed (no net improvement)
- What improved anyway:
  - one previously failing task now correctly performed `grant_app_permission("sms")`, but still failed the final environment assertion
  - one previously broad failure now completed nearly all expected actions and only missed the phone-side roaming toggle
- Remaining prompt gap:
  - when `check_app_permissions()` clearly omits `sms`, the agent can still ask the user to find a manual UI toggle instead of using `grant_app_permission(...)`

### Prompt changes planned for Iteration 3

- Clarify that missing permissions should be inferred directly from the `check_app_permissions()` output (absence means missing) and fixed via `grant_app_permission(...)`, even if the user does not see the setting in their UI.
- Strengthen MMS abroad flow to resolve phone Data Roaming early (before APN/permissions) whenever travel is known.

### Iteration 3 subset result (`3` tasks, `k=1`, serial rerun)

- Result: `2/3` passed (improved from `0/3`)
- Remaining failure pattern (`1` task):
  - hard-persona MMS case where `check_app_permissions()` shows `storage, phone` (no `sms`), but the agent still transfers instead of instructing the `grant_app_permission(..., "sms")` tool action.

### Prompt changes planned for Iteration 4

- Add a generic tool-first troubleshooting rule: when a supported fix tool exists and diagnostics already identify the missing/incorrect state, guide the user to perform that tool action directly before escalating.
- Clarify in MMS permissions guidance that `phone` permission does not substitute for `sms`.

### Iteration 4 result (`1` task, `k=1`, serial rerun)

- Result: `1/1` passed
- The remaining hard-persona MMS permission case was resolved after adding the tool-first troubleshooting rule and clarifying that `phone` permission does not replace `sms`.

## Current validated improvement summary (targeted reruns, `k=1`)

- Baseline provided run (`2026-02-23T23:13:59.842863...`): `97/114` passed, `17/114` failed
- Iteration 1 rerun on those 17 failed tasks: `14/17` passed
- Iteration 3 rerun on the remaining 3 tasks: `2/3` passed
- Iteration 4 rerun on the final remaining task: `1/1` passed
- Net effect on the original 17 failed baseline tasks (across targeted iterations): `17/17` resolved in validation reruns

## Full-Suite Check (`k=4`) After Prompt Tuning

- Run file: `data/simulations/2026-02-24T09:50:51.885542_telecom_llm_agent_gpt-5.4-0219-840-1p-int-ev3_user_simulator_gpt-4.1.json`
- Result: `436/456` passed (`95.6%`)
- This is a large improvement over the original provided `k=1` baseline, but still leaves tail failures in harder composite scenarios.

### Failure analysis from `k=4` run (20 failed trials)

- `16/20` failed trials are still MMS issues, mostly hard personas and high-composition scenarios.
- Dominant missed actions across failed trials:
  - `grant_app_permission` (11)
  - `refuel_data` (5)
  - `reseat_sim_card` (4)
- Two non-MMS tails also failed:
  - one mobile-data hard case missed phone-side roaming toggle after other troubleshooting
  - one service hard case transferred after reboot without completing remaining device-side fixes (APN/SIM)

### Generic prompt gaps observed in the remaining failures

- The agent can still transfer too early after an account-side fix (roaming/refuel) even when previously observed device-side issues remain unresolved (e.g., Airplane Mode ON, SIM missing, No Service).
- In some abroad mobile-data cases, the agent does not re-verify phone Data Roaming after APN reset/reboot before transferring.
- In long composite MMS cases, the agent sometimes completes many device checks but misses/omits the account-side `refuel_data` step before escalation.

### Iteration 5 prompt changes planned (post-`k=4` analysis)

- Require resolving previously observed basic service blockers first (Airplane Mode / No Signal / SIM missing) before concluding or pivoting to MMS-specific escalation.
- Re-check `check_network_status()` after APN reset/reboot in abroad mobile-data/MMS flows, because phone Data Roaming may still be OFF.
- Before transferring an MMS issue, require confirming both:
  - basic service is restored and phone-side MMS checks completed
  - data-usage overage has been checked/handled (refuel if user agrees)

### Iteration 5 prompt changes implemented

- Strengthened troubleshooting discipline:
  - do not claim device-side tools are unavailable before exhausting the relevant telecom checklist
- Service issue handling:
  - after line suspension is resolved and the line is resumed, continue device-side service troubleshooting if "No Service" persists (Airplane Mode / SIM / APN reset+reboot)
- Mobile-data handling:
  - if APN reset/reboot has happened and data still has no connection, re-run `check_network_status()` before transfer and fix any newly visible blocker
  - when the user needs "excellent" speed and current speed is below excellent, check `check_data_restriction_status()` and `check_vpn_status()` before transfer
  - before transferring unresolved mobile-data issues, explicitly call `get_data_usage(customer_id, line_id)` if not already checked
- MMS handling:
  - before transferring unresolved MMS issues, explicitly call `get_data_usage(customer_id, line_id)` if not already checked, and handle overage/refuel if applicable
  - after `check_app_permissions(...)`, directly instruct the exact `grant_app_permission(...)` call(s) for any missing permission(s) shown by the tool instead of asking the user to manually interpret the UI

### Iteration 5 validation plan

- Re-run only the task IDs that failed in the `k=4` full run (k=1) to check whether the new generic prompt constraints reduce transfer-too-early and missed-action failures.

### Iteration 5 validation result (`k=4` failed-ID subset, unique task IDs only, `k=1`)

- Run file: `data/simulations/telecom_prompt_iter5_k4fails18_k1.json`
- Result: `17/18` passed (`94.44%`) on the previously failed task-ID subset from the `k=4` full run.
- Major recovered patterns:
  - mobile-data roaming re-check / `toggle_roaming`
  - mobile-data `disconnect_vpn` + `toggle_data_saver_mode`
  - service issue post-resume continuation (`reset_apn_settings`, extra `reboot_device`, `reseat_sim_card`)
  - MMS `refuel_data` and app-permission actions in long composite scenarios
- Remaining failure (`1`):
  - `[mms_issue]break_app_sms_permission|data_usage_exceeded|user_abroad_roaming_disabled_on[PERSONA:None]`
  - Agent correctly identified missing `sms` permission from `check_app_permissions(...)` (`storage, phone`) but still asked for another manual UI check and transferred instead of directly instructing `grant_app_permission(..., \"sms\")`.

### Iteration 6 micro-patch planned

- In MMS permissions guidance, explicitly forbid repeated UI-check loops when `check_app_permissions(...)` repeatedly omits a required permission; require immediate `grant_app_permission(...)` instruction instead.

### Iteration 6 validation result (`1` task, `k=1`)

- Run file: `data/simulations/telecom_prompt_iter6_single_k1.json`
- Task: `[mms_issue]break_app_sms_permission|data_usage_exceeded|user_abroad_roaming_disabled_on[PERSONA:None]`
- Result: `1/1` passed
- Confirmed fix: agent directly executed the missing `grant_app_permission` path (along with `refuel_data` and `enable_roaming`) instead of looping on repeated UI checks.

## Consolidation Pass

- Because `main_policy.md` and `tech_support_manual.md` are rendered together, duplicated instructions were compacted.
- `main_policy.md` now keeps the account-scope rules (for example account-side roaming enablement) and defers device-side troubleshooting details to the technical manual.
- Detailed operational troubleshooting rules remain in `tech_support_manual.md`.
- The MMS permission section in the technical manual was consolidated so the same `check_app_permissions(...)` -> `grant_app_permission(...)` rule is stated once, with the same behavioral requirement but less repetition.
