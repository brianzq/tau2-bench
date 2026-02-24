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
