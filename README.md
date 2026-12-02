# Waiver Register

A one-use buyer exception can excuse one specified breach while preserving another duty on the same order. GenLayer validators assess the semantic fit between the jointly confirmed incident and the written exception; the contract enforces scope, evidence binding, deadlines, replay protection, and atomic settlement.

## Featured order 41 — StudioNet proof

The contract freezes two different scopes from the waiver:

| Obligation | Frozen scope | Exact clause |
|---|---|---|
| TIMELINESS | `WAIVABLE` | “when the carrier reschedules collection” |
| INSPECTION | `PRESERVED` | “All inspection requirements still apply.” |

The parties jointly confirmed that the courier moved collection, delivery arrived one day late, and inspection documentation was missing. The timeliness claim uses a paraphrase (“shifted pickup to a later slot”), so the live result demonstrates semantic cause matching rather than keyword equality.

| Live step | Timeliness enforceable | Inspection enforceable | Uses remaining | Verified result |
|---|---:|---:|---:|---|
| Initial jointly confirmed incident | Yes | Yes | 1 | Both duties begin enforceable |
| Inspection claim decided | Yes | Yes | 1 | `OUT_OF_SCOPE`; preserved duty stayed enforceable |
| Timeliness claim decided | No | Yes | 0 | `COVERED`; only timeliness was discharged |
| Separate later qualifying delivery | Yes | Yes | 0 | `OUT_OF_SCOPE`; consumed use cannot be reused |

The separate no-agreed-cause case returned `INSUFFICIENT` in direct mode. It is recorded as local test evidence, not as a StudioNet adjudication.

## Reproduce the local checks

From the project root:

```powershell
python -m pytest -p no:cacheprovider -q tests/direct/test_waiver_register.py
python -c "from genvm_linter.cli import cli; cli()" check contracts/waiver_register.py --json
python -c "from genvm_linter.cli import cli; cli()" schema contracts/waiver_register.py
python verify_evidence.py
```

The direct suite passed 11 tests. GenVM lint and SDK validation passed three checks. The ABI has 11 methods and a 15-parameter constructor; `late_days` is frozen and jointly confirmed with the incident, and `file_claim` neither accepts nor stores it. `verify_evidence.py` is read-only.

`pyright` was not installed, so the optional typecheck was not run. The pytest integration suite was not rerun; the complete ordered workflow below was run through the StudioNet CLI runner instead.

## Contract behavior

- The buyer deploys the register and declares each obligation `WAIVABLE` or `PRESERVED`, with an exact waiver excerpt for each scope. Buyer-only revisions preserve those scope declarations and quotes in the immutable revision record.
- `open_incident` freezes facts and structured lateness. The other party confirms both exact values. Claims bind to the jointly confirmed incident, order, named duty, and current waiver revision.
- `adjudicate_claim` snapshots primitive inputs before creating nondeterministic callbacks. Repeated facts, preserved scope, excess structured lateness, and exhausted uses return deterministic `OUT_OF_SCOPE` before validator execution.
- For a waivable obligation with remaining uses, GenLayer judges semantic cause and duty fit. Validators independently assess the verdict and whether the leader's exact citations support it. Their own valid quotes may use different wording.
- `COVERED` discharges only the named obligation and consumes one use atomically. `is_obligation_enforceable(incident_id, obligation_id)` returns state for that specific incident; `get_summary` reports terms and scope, not global enforcement flags.

## StudioNet evidence

- **GenLayer Explorer Contract (separate typed evidence):** [0xA251375D69DDC868CB1597F554De0a353bBBFdA9](https://explorer-studio.genlayer.com/address/0xA251375D69DDC868CB1597F554De0a353bBBFdA9). The Studio Explorer page showed this exact address and the deployment transaction as `FINALIZED`, `GenVM SUCCESS`, and `Accepted` on chain 61999.
- **Deployment transaction:** [0xebec020fe9a8fce6cab48ffb175110321c9902b20fe3e9931025b4a7b4a848f3](https://explorer-studio.genlayer.com/tx/0xebec020fe9a8fce6cab48ffb175110321c9902b20fe3e9931025b4a7b4a848f3).
- **Inspection denial:** [0xa8a313e5fd3c4f1fa751d2ce072e0d18b839742d038c32244568e54991cd3b89](https://explorer-studio.genlayer.com/tx/0xa8a313e5fd3c4f1fa751d2ce072e0d18b839742d038c32244568e54991cd3b89).
- **Timeliness coverage:** [0x76e9e6d5545f335363d2815baabbac4223bfd84bebaf3216b1cb08b172dbf419](https://explorer-studio.genlayer.com/tx/0x76e9e6d5545f335363d2815baabbac4223bfd84bebaf3216b1cb08b172dbf419).
- **Later-use denial:** [0x1f1a51f6011259719e3e72919cd08bf0838b536075e3c1a0c3fe8c39ccea2afa](https://explorer-studio.genlayer.com/tx/0x1f1a51f6011259719e3e72919cd08bf0838b536075e3c1a0c3fe8c39ccea2afa).
- **Public source repository:** https://github.com/JWattjr/waiver-register-genlayer.

Local source SHA-256: `fbcdbb24b4a55074046f5b9b805d30cdacf1add18412abb2a26c57f9b8558c45`. The CLI's deployed-source readback matched after terminal-newline normalization (normalized SHA-256 `d70e9256063887084862aba7faf281d0b2adc32c01a88e28dc8ca9b274667d98`). Full before/after state snapshots, all transaction hashes, and typed evidence are in `proof_manifest.json` and `evidence/receipts.json`. The nonessential `random_seed` field is redacted from the saved CLI transcript copies; transaction IDs, validator vote hashes, outcomes, and state reads are preserved.

The previous E7 revision, including its finalized no-majority inspection attempt, remains preserved in `proof_manifest_pre_scope_revision.json` and `evidence/receipts_pre_scope_revision.json`. It was not retried or appealed. The older pre-revision archive is in `proof_manifest_before_revision.json` and `evidence/receipts_before_revision.json`.

## Distinctiveness and review limits

The build brief identifies MatchRight as the closest comparator and frames Waiver Register's distinction as obligation-level enforceability plus a bounded use count. This is a brief-level comparison, not an independent source-code audit of MatchRight. The closest local portfolio overlap is `parametric-coverage-pool`, which centers underwriter shares, premiums, multiple policies, and pooled collateral. The same-week `calibrated-forecast-pool` centers sealed forecasts and score-based allocation. Waiver Register has no pooled capital, payout, forecast, or score market; it changes enforceability for one named duty against agreed incident facts. This local comparison is not an ecosystem-wide novelty finding.

| Readiness area | Assessment |
|---|---|
| Technical | Ready: lint, ABI, 11 direct tests, source match, and all three decisive StudioNet outcomes pass |
| Distinctiveness | Defensible with stated limits; no ecosystem-wide novelty audit |
| Evidence | Ready: direct typed Explorer Contract link, deployment/source evidence, scenario transaction links, and before/after reads |
| Score | No maximum score is promised; check the Portal's current official rubric at submission time |

The draft Portal fields are included in `proof_manifest.json`. Materials are ready to hand off; final Portal submission has not been made. Repository visibility was not changed.

## GPT-6 handoff prompt

> Review the Waiver Register project against the current official Builder → Intelligent Contracts submission requirements. Treat the November 11 guidance and the README's comparator discussion as learned review guidance, not official criteria or a point guarantee. Check technical readiness, distinctiveness, and evidence readiness separately. Verify that the deployed StudioNet address is `0xA251375D69DDC868CB1597F554De0a353bBBFdA9`, that the direct Explorer Contract URL is a separate typed evidence entry, that the public repository points to this source and evidence revision, and that the ordered StudioNet receipts agree with the manifest. Note that the separate `INSUFFICIENT` case is direct-test-only. Do not change contract behavior, redeploy, submit the Portal form, or change repository visibility. Return the exact fields/evidence to enter, any concrete remaining blocker, and a short user handoff.

## Portal draft — Builder → Intelligent Contracts

- **Title:** Waiver Register
- **Summary:** A one-use buyer exception with jointly agreed facts and obligation-level discharge.
- **Problem:** A buyer may excuse one delivery breach without excusing another obligation on the same shipment.
- **GenLayer judgment:** Do the named waivable obligation and jointly agreed incident facts fit the written exception?
- **Deterministic enforcement:** Frozen parties and order, explicit obligation scope, incident-scoped enforceability, structured lateness, immutable revisions, expiry, replay protection, and atomic one-use settlement.
- **Evidence — GenLayer Explorer Contract:** <https://explorer-studio.genlayer.com/address/0xA251375D69DDC868CB1597F554De0a353bBBFdA9>
- **Additional evidence:** deployment transaction, decisive adjudication transactions, source revision, and public repository (listed separately in `proof_manifest.json`).
- **Status:** Draft only; no Portal submission has been made.
