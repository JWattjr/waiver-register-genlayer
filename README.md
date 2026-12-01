# Waiver Register

A buyer can excuse one specified breach without waiving another obligation on the same order. GenLayer validators independently assess whether jointly agreed incident evidence fits the written exception. Contract code binds the parties, order and obligation IDs, expiry, confirmed lateness, immutable revisions, replay protection, and one-use settlement.

## Featured order 41

Waiver: “For order 41, we will accept one delivery up to two days late when the carrier reschedules collection. All inspection requirements still apply.”

| Observed StudioNet step | Claim state | Uses left | Result |
|---|---|---:|---|
| Deployment | Source verified | 1 | Finalized, GenVM success, consensus accepted |
| Joint incident record | Confirmed by both parties | 1 | Accepted writes |
| Inspection claim | Pending | 1 | Adjudication finalized `UNDETERMINED / MAJORITY_DISAGREE` |
| Timeliness claim | Not adjudicated | 1 | Stopped after the no-majority receipt |
| Later qualifying delivery | Not run | 1 | No transaction sent |

The incident records one day of lateness, the moved courier collection, and missing inspection paperwork. The inspection adjudication transaction finalized with two `AGREE` and three `DISAGREE` validator votes. The leader execution succeeded, but the validators did not reach a majority. A readback confirms the inspection claim remains `PENDING`, both obligations remain enforceable, and the one-use balance remains one. The saved receipt does not expose validator-level rationales.

## Contract interface

- The constructor freezes the buyer, supplier, order, obligation IDs, waiver text, expiry, two-day limit, and one maximum use. The named buyer must deploy it.
- `open_incident` freezes the shared facts and structured `late_days` value. `confirm_incident` requires the other party to confirm both values exactly.
- `file_claim` binds a fresh claim ID to the incident, order, obligation, and waiver revision. Claim filers cannot supply or reduce lateness.
- `adjudicate_claim` checks expiry, revision, joint confirmation, lateness, and replay state. Validators independently assess the proposed result and its exact cited passages. Valid quote wording can differ. A covered result and one-use decrement commit in one transaction.
- `get_summary` reports the register-wide terms. `is_obligation_enforceable(incident_id, obligation_id)` reports incident-scoped enforceability.

## Local checks

- GenVM lint and SDK validation: passed (3 checks) with the pinned runner.
- ABI schema: passed; 11 methods, with `late_days` confirmed at incident open/confirm and removed from `file_claim`.
- Direct tests: 9 passed in an isolated test harness. The harness keeps the test plugin’s automatic artifact cleanup away from the project’s compatibility CLI bundle.
- Source readback: exact match after normalizing terminal newlines.
- `python verify_evidence.py`: read-only manifest/source check.

The integration suite was not rerun in this revision. A previous run under Python 3.14.2 failed during the prerelease GenLayer SDK import, before scenarios started.

## Network proof

Pinned runner: `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6`.

The revised deployment is on StudioNet, chain ID 61999. [GenLayer Explorer Contract](https://explorer-studio.genlayer.com/address/0xE7B027ac1e4830F78Da5903Bb0ae5006838A18B5) opens this exact contract address and shows its deployment as finalized, GenVM successful, and accepted. The separate [deployment transaction](https://explorer-studio.genlayer.com/tx/0x90d39f5b430873a5c4a3068c4287da7ccb3cacbd2521cf81ff32aee74f5a3346) is finalized and accepted.

Local source SHA-256: `61b99020f277ffd1d562807c3efad36322c7574cb2cb754b8eaf06e6022cc8a1`. The normalized deployed-code readback SHA-256 is `429b2fe6551c37974f9edce0a648bfbe6af988a4f2a32e58ac86fa0a56470764`.

Accepted incident and claim writes are recorded in `proof_manifest.json` and `evidence/receipts.json`. The [inspection adjudication transaction](https://explorer-studio.genlayer.com/tx/0xc89794556551abaaed3216bfb2255f3c3a796cf93ff2f6817f77671c9fc9eca9) finalized `UNDETERMINED / MAJORITY_DISAGREE`. The transaction was not retried or appealed. Timeliness coverage and exhausted-use denial remain unverified live scenarios.

The prior deployment and all eight prior receipt records are preserved in `proof_manifest_before_revision.json` and `evidence/receipts_before_revision.json`.

## Distinctiveness comparison

The build brief names MatchRight as a close comparator and locates this prototype's proposed distinction in the state it preserves: which obligation remains enforceable and how many waiver uses remain. That is a brief-level comparison; this package does not claim an independent source-code audit of MatchRight.

The closest local portfolio overlap is `parametric-coverage-pool`: both assess incident evidence. Its mechanism centers underwriter shares, premiums, multiple policies, and aggregate collateral; Waiver Register has no pooled capital or payout and changes only a named obligation's enforceability under a bounded one-use waiver.

The same-week `calibrated-forecast-pool` uses sealed forecasts and score-based allocation from a fixed pot. Waiver Register has no stake pot or forecast scoring; it resolves jointly confirmed incident facts against a named obligation.

Semantic evidence assessment is shared infrastructure, not the claimed distinction. This is a local mechanism comparison, not an ecosystem-wide novelty finding or a points prediction.
## Submission draft — Builder → Intelligent Contracts

- Title: Waiver Register
- Summary: A one-use buyer exception with jointly agreed facts and obligation-level discharge.
- Problem: A buyer may excuse one delivery breach without excusing another obligation on the same shipment.
- GenLayer judgment: Do the named obligation and jointly agreed incident facts fit the written exception?
- Deterministic enforcement: Party and order binding, incident-scoped obligations, agreed lateness, immutable revisions, expiry, replay rules, and atomic use count.
- Evidence — **GenLayer Explorer Contract**: <https://explorer-studio.genlayer.com/address/0xE7B027ac1e4830F78Da5903Bb0ae5006838A18B5>
- Evidence — deployment transaction: <https://explorer-studio.genlayer.com/tx/0x90d39f5b430873a5c4a3068c4287da7ccb3cacbd2521cf81ff32aee74f5a3346>
- Evidence — source revision: SHA-256 `61b99020f277ffd1d562807c3efad36322c7574cb2cb754b8eaf06e6022cc8a1`.
- Evidence — adjudication: [finalized no-majority transaction](https://explorer-studio.genlayer.com/tx/0xc89794556551abaaed3216bfb2255f3c3a796cf93ff2f6817f77671c9fc9eca9); record it as `UNDETERMINED / MAJORITY_DISAGREE`.
- Status: Draft only. No Portal submission has been made.

## Next readiness gate

Technical deployment and source verification pass. High-confidence submission readiness still requires a reviewed response to the live validator disagreement, a fresh deployment if the contract changes, and accepted live evidence for inspection denial, timeliness coverage, and exhausted-use denial. Keep the current receipt as the failed first attempt; do not retry or appeal it.

For a later source revision, first obtain design confirmation. Then update the contract and tests, run lint/schema/direct checks, scan the complete public payload for secrets, deploy once to StudioNet, verify its Explorer contract entry and source readback, and run the ordered live scenarios once. Add the direct Explorer Contract URL as a separate typed evidence entry. Keep final Portal submission for the user.
