# Waiver Register

A buyer can excuse one specified breach without waiving another obligation on the same order. GenLayer validators independently assess whether the jointly agreed incident evidence fits the written exception. Contract code owns parties, order and obligation IDs, expiry, numeric lateness, immutable revisions, replay protection, and atomic one-use settlement.

## Featured order 41

Waiver: “For order 41, we will accept one delivery up to two days late when the carrier reschedules collection. All inspection requirements still apply.”

| Observed StudioNet step | Timeliness obligation | Inspection obligation | Uses left | Result |
|---|---|---|---:|---|
| Initial read | Enforceable | Enforceable | 1 | Verified |
| Inspection claim | Enforceable | Enforceable | 1 | `OUT_OF_SCOPE`, finalized |
| Timeliness claim | Enforceable | Enforceable | 1 | Finalized `UNDETERMINED`; claim remains pending |
| Later qualifying delivery | Not run | Not run | 1 | Stopped after no-majority receipt; no retry |

The agreed facts say the courier moved collection, delivery arrived one day late, and inspection documentation was missing. “The courier shifted pickup to a later slot” paraphrases “carrier reschedules collection.” The live inspection case returned `OUT_OF_SCOPE` with the exact passage “All inspection requirements still apply.” The timeliness case did not reach a verdict: its receipt finalized `UNDETERMINED` with `MAJORITY_DISAGREE`. The pending claim remained undisclosed, both duties stayed enforceable, and the use count stayed at one. The expected one-use timeliness discharge and later exhausted-use denial are covered by direct tests but are not claimed as live results.

## Two-minute local reproduction

Requires Python, pytest, genlayer-py, genlayer-test, and genvm-linter. The local direct-test reproduction uses the versions installed for the verified run. From this folder, run:

    python -m pip install genlayer-py==0.18.0 genlayer-test==0.29.2 genvm-linter==0.11.1rc2 pytest
    genvm-lint check contracts/waiver_register.py --json
    python -m pytest -q tests/direct
    python demo.py

Direct mode runs leader logic and deterministic state transitions. The language-model result is mocked for repeatable local tests; this does not prove validator consensus or a network deployment.

## Contract interface

- The constructor freezes buyer, supplier, order, timeliness and inspection obligation IDs, waiver text, expiry, two-day limit, and one maximum use. The deploying sender must be the named buyer.
- open_incident stores immutable facts and their hash. The other party confirms the exact text with confirm_incident.
- file_claim binds a fresh claim ID to the frozen incident, order, obligation, and waiver revision. Pending claims reserve no capacity.
- adjudicate_claim checks expiry, revision, jointly attested facts, structured lateness, and replay state. Validators independently rerun the substance judgment. The verdict and any one-use decrement commit in one transaction.
- close_claim releases an abandoned pending claim. Any later adjudication fails. A buyer revision creates a new immutable record; claims against older text fail as stale.
- get_summary, get_claim, get_incident, get_waiver_revision, and is_obligation_enforceable are read-only views.

## Network proof status

The pinned runner is `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6`. The deployed address is [0x4Fdfe7E7C0fd18D84c5A98F994Aa586409792eAb](https://explorer-studio.genlayer.com/address/0x4Fdfe7E7C0fd18D84c5A98F994Aa586409792eAb) on StudioNet (chain ID 61999). The Explorer page was opened and showed this exact address, the deployment transaction, `FINALIZED`, GenVM `SUCCESS`, and consensus `Accepted`. The deployment transaction is [0x03f305629420fb88e10224f7cccc006dca3b516e0ef1d73beb67071742c998b4](https://explorer-studio.genlayer.com/tx/0x03f305629420fb88e10224f7cccc006dca3b516e0ef1d73beb67071742c998b4).

The local source revision is SHA-256 `58268fcc61c44c848498b10ad82046fcc8c02b8adc0a1ee8815d099f648fd9bc`. `genlayer code` readback matches the local contract text after newline normalization, and the live schema exposes 11 methods, six writes, five views, and the expected 11 constructor arguments. The initial `get_summary` read showed order `41`, revision `1`, both obligations enforceable, and one use.

The live sequence opened the jointly confirmed incident and filed both claims. [Inspection adjudication](https://explorer-studio.genlayer.com/tx/0x1774c8fa095b8663b0ad54490e06c4701ffd7058c16ec7c4e76312fd009b018d) finalized successfully as `OUT_OF_SCOPE`; before/after reads show one use remains and both obligations remain enforceable. [Timeliness adjudication](https://explorer-studio.genlayer.com/tx/0x6dd5a43fdecb3a98fb64e7ea6681ecd78dac735a1a7165aa0c76ff026f1f03c3) finalized `UNDETERMINED` with `MAJORITY_DISAGREE`: five votes were revealed, three `DISAGREE` and two `IDLE`. State reads confirm the claim remains `PENDING`, both obligations remain enforceable, and one use remains. The later-delivery live write was not sent. The receipt and state reads are preserved in `proof_manifest.json` and `evidence/receipts.json`; the transaction was not retried or appealed.

The fee-aware CLI 0.40.3 was used with the existing development wallets. The CLI initially encoded numeric-looking string arguments as integers; that finalized constructor error is preserved in the attempt history. The local compatibility CLI parser was adjusted for quoted JSON strings before the successful deployment. No private keys were exported. Stable direct mode passes six tests. The v0.6 prerelease `gltest` stack fails during GenLayer stdlib import under Python 3.14.2 before tests run; the live transaction sequence therefore used the CLI and existing wallet store.

Run `python verify_evidence.py` for read-only source-hash and deployment-manifest checks. It submits no transactions.

## Draft Portal fields: Builder → Intelligent Contracts

- Title: Waiver Register
- Summary: A one-use buyer exception with jointly agreed facts and obligation-level discharge.
- Problem: A buyer may excuse one delivery breach without excusing another obligation on the same shipment.
- GenLayer judgment: Do the named obligation and agreed incident facts fit the written exception?
- Deterministic enforcement: Parties, order and obligation binding, immutable revisions, deadlines, structured lateness, replay rules, closure, and atomic use count.
- Evidence — GenLayer Explorer Contract: `https://explorer-studio.genlayer.com/address/0x4Fdfe7E7C0fd18D84c5A98F994Aa586409792eAb` (separate typed entry; StudioNet address verified).
- Evidence — deployment transaction: `https://explorer-studio.genlayer.com/tx/0x03f305629420fb88e10224f7cccc006dca3b516e0ef1d73beb67071742c998b4`.
- Evidence — source revision: SHA-256 `58268fcc61c44c848498b10ad82046fcc8c02b8adc0a1ee8815d099f648fd9bc`.
- Evidence — decisive live transaction: inspection denial above; timeliness adjudication ended `UNDETERMINED` and remains pending. Do not describe it as a successful `COVERED` result.
- Status: Draft only; no Portal submission.

## Independent review handoff

Independent review handoff — keep readiness separate:

- Technical: local lint, schema, and six stable direct tests pass; deployment and source are verified. The timeliness live adjudication had no validator majority, so the covered path is not live-verified.
- Distinctiveness: assess the obligation-scoped exception and jointly frozen evidence against close same-week mechanisms, including MatchRight, without treating this prototype distinction as an award claim.
- Evidence: the direct contract Explorer link and an on-chain `OUT_OF_SCOPE` result are verified; the timeliness receipt is an actual finalized no-majority outcome; the exhausted-use live scenario was not run.

Review the pinned runner warning, fee budget and estimate handling, sender APIs, validator independence and quote comparison, atomicity under consensus, replay semantics across incidents, and exhausted-use denial. Key invariant: only a validator-agreed `COVERED` result on the current waiver revision and an undisclosed incident can discharge its named obligation and consume one use atomically.

## Limitations

Local lint, ABI/schema validation, syntax parsing, and all six stable direct transition tests pass. The v0.6 prerelease direct suite fails during runner setup under Python 3.14.2. In the live run, inspection returned `OUT_OF_SCOPE`, but timeliness finalized `UNDETERMINED` with no validator majority; therefore the covered and later-exhausted-use live paths remain unverified. Earlier deployment failures and the successful deployment receipt are preserved in the manifest and receipt file.
