# Telecom Prompt Optimization Log

## Iteration 0 Baseline
- Run file: `data/simulations/telecom_prompt_opt_iter0_baseline_k1_xhigh.json`
- Agent model: `openai/gpt-5.4-0219-1020-1p-int-ev3`
- User model: `gpt-4.1`
- Result: 103/114 passed, `pass@1 = 0.9035`
- Common failure patterns:
  - The agent transferred before finishing the remaining applicable troubleshooting steps.
  - The agent did not use the right verification tool before deciding to transfer.
  - The MMS permission rule was too strict when only one permission was missing.
  - The manual did not make it explicit enough that `toggle_*` actions can flip a correct setting into the wrong state.

## Iteration 1 Prompt Changes
- Expanded the top-level troubleshooting rule to require continuing through remaining applicable checks one step at a time before transfer.
- Added a toggle-safety rule so toggle actions are only used after confirming the current state.
- Strengthened mobile-data verification guidance around `run_speed_test()` and slow-speed complaints.
- Made Data Saver more explicit for slow-speed issues.
- Clarified MMS prerequisites and diagnosis order, including abroad roaming and data-overage blockers.
- Fixed the MMS permission rule so a single missing permission still triggers the corresponding grant action.

## Iteration 1 Validation
- Failed-task rerun: `data/simulations/telecom_prompt_opt_iter1_failed11_k1_xhigh.json`
- Result: 11/11 passed
- Full rerun: `data/simulations/telecom_prompt_opt_iter1_full_k1_xhigh.json`
- Result: 113/114 passed, `pass@1 = 0.9912`
- Residual miss: one hard MMS case still transferred after APN reset instead of continuing to the Wi-Fi Calling and app-permission checks.

## Iteration 2 Prompt Change
- Added an explicit instruction that if MMS still fails after APN reset and reboot, the agent must continue to the Wi-Fi Calling and Messaging App Permissions checks before transferring.

## Iteration 2 Validation
- Single rerun: `data/simulations/telecom_prompt_opt_iter2_single_k1_xhigh.json`
- Result: 1/1 passed
- This removes the lone residual failure from the `113/114` full rerun.

## Iteration 3 Prompt Changes
- Strengthened the toggle rule so the agent must trust post-toggle tool output and confirm Wi-Fi is actually OFF before treating a cellular/MMS test as valid.
- Added guidance to explicitly clarify travel status when Data Roaming is OFF but the user's location is still unknown, then resolve roaming first if the user is abroad.
- Broadened the VPN rule so a connected VPN should still be removed for slow-data complaints when speed remains below the user's needed level after basic network, roaming, and Data Saver checks.
- Added an explicit rule that if the user reports a required MMS app permission is missing, the agent must instruct the matching `grant_app_permission(...)` action before transferring.

## Iteration 4 Prompt Changes
- Added an explicit roaming rule that if `check_network_status()` already shows Data Roaming is ON, the agent must leave it alone and not ask the user to "make sure" it is on again.
- Added an MMS prerequisite guardrail that the agent must not move to later MMS-specific checks while webpage loading still fails or `run_speed_test()` still returns `No Connection`, even if the status bar shows 4G/5G.

## Iteration 2 Recheck
- Full rerun: `data/simulations/telecom_prompt_opt_iter2_full_k1_xhigh.json`
- Result: 109/114 passed, `pass@1 = 0.9561`
- Residual misses clustered around permission confirmation, roaming clarification, VPN cleanup for slow-data complaints, and re-toggling already-correct settings.

## Iteration 3 Validation
- Failed-task rerun: `data/simulations/telecom_prompt_opt_iter3_failed4_k1_xhigh.json`
- Result: 3/4 passed
- Additional single rerun: `data/simulations/telecom_prompt_opt_iter3_single1_k1_xhigh.json`
- Result: 1/1 passed
- Residual miss: one hard MMS case still asked the user to "make sure" Data Roaming was on even though it was already confirmed on, which flipped the setting the wrong way and kept mobile data broken.

## Iteration 4 Validation
- Single rerun: `data/simulations/telecom_prompt_opt_iter4_single1_k1_xhigh.json`
- Result: 1/1 passed
- Full rerun: `data/simulations/telecom_prompt_opt_iter4_full_k1_xhigh.json`
- Result: 114/114 passed, `pass@1 = 1.0000`

## Iteration 4 k=4 Run
- Full `k=4` launched: `data/simulations/telecom_prompt_opt_iter4_full_k4_xhigh.json`
- Status at log time: run in progress; the live console output shows trial 1 completed cleanly and trial 2 has started.

## Iteration 5 Prompt Changes
- Strengthened the roaming rule so that when `check_network_status()` already shows Data Roaming is ON, the agent must explicitly tell the user to leave it ON and move to the next check instead of mentioning the toggle again.
- Added a tool-authority rule for MMS app permissions: when tool output and the user's summary disagree, the agent must trust the latest `check_app_permissions()` or `check_app_status()` result and explicitly instruct the matching `grant_app_permission(...)` action for any missing `sms` or `storage` permission.
