import json
import pytest

import ast
from pathlib import Path

_contract_path = Path(__file__).resolve().parents[2] / "contracts" / "waiver_register.py"
_contract_tree = ast.parse(_contract_path.read_text(encoding="utf-8"))
_helper_nodes = [node for node in _contract_tree.body
                 if isinstance(node, ast.FunctionDef)
                 and node.name in {"_valid_judgment", "_validator_accepts"}]
assert {node.name for node in _helper_nodes} == {"_valid_judgment", "_validator_accepts"}
_helper_scope = {}
exec(compile(ast.Module(body=_helper_nodes, type_ignores=[]), str(_contract_path), "exec"), _helper_scope)
_validator_accepts = _helper_scope["_validator_accepts"]

WAIVER = "For order 41, we will accept one delivery up to two days late when the carrier reschedules collection. All inspection requirements still apply."
FACTS = "The courier moved the collection. Delivery arrived one day after the due date. Inspection documentation was missing."
EXPIRY = 1769904000
ORDER = "41"

@pytest.fixture
def rig(direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie, monkeypatch):
    direct_vm.warp("2026-01-01T00:00:00Z")
    direct_vm.sender = direct_alice
    contract = direct_deploy("contracts/waiver_register.py", direct_alice, direct_bob, ORDER,
        "TIMELINESS", "Delivery arrives by the due date.", "INSPECTION",
        "Inspection records accompany the shipment.", WAIVER, "WAIVABLE",
        "when the carrier reschedules collection", "PRESERVED",
        "All inspection requirements still apply.", EXPIRY, 2, 1)
    import genlayer.gl as sdk
    def prompt(text, **kwargs):
        payload, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
        if payload["obligation_id"] == "INSPECTION":
            verdict, quote, reason = "OUT_OF_SCOPE", "All inspection requirements still apply.", "The exception preserves inspection duties."
        elif "no agreed cause" in payload["incident_facts"]:
            verdict, quote, reason = "INSUFFICIENT", "when the carrier reschedules collection", "Agreed facts do not identify a cause."
        else:
            verdict, quote, reason = "COVERED", "when the carrier reschedules collection", "The courier moved pickup to a later slot; it is the confirmed cause."
        fact_quote = "The courier moved the collection." if "The courier moved the collection." in payload["incident_facts"] else payload["incident_facts"]
        if "proposal" in payload:
            proposed = payload["proposal"]
            return {"verdict": verdict, "waiver_quote": quote, "facts_quote": fact_quote,
                    "proposal_supported": proposed.get("verdict") == verdict
                        and proposed.get("waiver_quote") in payload["waiver"]
                        and proposed.get("facts_quote") in payload["incident_facts"],
                    "reason": "The proposed passages and verdict are supported."}
        return {"verdict": verdict, "waiver_quote": quote, "facts_quote": fact_quote, "reason": reason}
    monkeypatch.setattr(sdk.nondet, "exec_prompt", prompt)
    return contract, direct_vm, direct_alice, direct_bob, direct_charlie

def add_incident(rig, key="incident-1", facts=FACTS, late_days=1):
    contract, vm, buyer, supplier, _ = rig
    vm.sender = supplier
    contract.open_incident(key, facts, late_days)
    vm.sender = buyer
    contract.confirm_incident(key, facts, late_days)

def file(rig, claim, incident="incident-1", order=ORDER, obligation="TIMELINESS", text="Carrier collection was moved; delivery arrived a day late.", caller=None):
    contract, vm, buyer, supplier, _ = rig
    vm.sender = caller or supplier
    contract.file_claim(claim, incident, order, obligation, text)

def test_featured_ordered_walkthrough(rig):
    contract, vm, buyer, supplier, _ = rig
    add_incident(rig)
    file(rig, "inspection-claim", obligation="INSPECTION", text="Inspection paperwork was not provided.")
    file(rig, "timeliness-claim")
    assert json.loads(contract.get_claim("inspection-claim"))["status"] == "PENDING"
    assert json.loads(contract.get_claim("timeliness-claim"))["status"] == "PENDING"
    assert "late_days" not in json.loads(contract.get_claim("timeliness-claim"))
    assert json.loads(contract.get_incident("incident-1"))["late_days"] == 1
    assert contract.get_summary()["uses_remaining"] == 1
    vm.sender = buyer
    contract.adjudicate_claim("inspection-claim")
    assert json.loads(contract.get_claim("inspection-claim"))["verdict"] == "OUT_OF_SCOPE"
    assert contract.get_summary()["uses_remaining"] == 1
    contract.adjudicate_claim("timeliness-claim")
    assert json.loads(contract.get_claim("timeliness-claim"))["verdict"] == "COVERED"
    assert contract.get_summary()["uses_remaining"] == 0
    assert not contract.is_obligation_enforceable("incident-1", "TIMELINESS")
    assert contract.is_obligation_enforceable("incident-1", "INSPECTION")
    with vm.expect_revert("already discharged"):
        file(rig, "replay-on-same-incident", text="Try the same incident again.")

def test_final_use_competition_is_atomic_and_exhaustion_is_decided(rig):
    contract, vm, buyer, supplier, _ = rig
    add_incident(rig, "incident-a")
    add_incident(rig, "incident-b", facts=FACTS + " This is a separately identified shipment.")
    add_incident(rig, "incident-c")
    file(rig, "eligible-a", incident="incident-a")
    file(rig, "eligible-b", incident="incident-b")
    file(rig, "repeated-facts", incident="incident-c")
    vm.sender = buyer
    contract.adjudicate_claim("eligible-a")
    contract.adjudicate_claim("eligible-b")
    assert contract.get_summary()["uses_remaining"] == 0
    assert json.loads(contract.get_claim("eligible-a"))["verdict"] == "COVERED"
    assert json.loads(contract.get_claim("eligible-b"))["verdict"] == "OUT_OF_SCOPE"
    contract.adjudicate_claim("repeated-facts")
    assert json.loads(contract.get_claim("repeated-facts"))["verdict"] == "OUT_OF_SCOPE"

def test_wrong_signer_order_expiry_boundary_replay_and_stale_revision(rig):
    import genlayer.gl as sdk
    contract, vm, buyer, supplier, stranger = rig
    vm.sender = supplier
    with vm.expect_revert("only buyer"):
        contract.revise_waiver(WAIVER, EXPIRY, 2, 1, "WAIVABLE",
                               "when the carrier reschedules collection", "PRESERVED",
                               "All inspection requirements still apply.")

    add_incident(rig)
    with vm.expect_revert("order does not match"):
        file(rig, "wrong-order", order="42")
    file(rig, "expires")
    vm.warp("2026-02-01T00:00:00Z")
    sdk.message_raw["datetime"] = "2026-02-01T00:00:00Z"
    with vm.expect_revert("waiver expired"):
        contract.adjudicate_claim("expires")
    vm.warp("2026-01-01T00:00:00Z")
    sdk.message_raw["datetime"] = "2026-01-01T00:00:00Z"
    vm.sender = buyer
    contract.revise_waiver(WAIVER + " Revised.", EXPIRY, 2, 1, "WAIVABLE",
                           "when the carrier reschedules collection", "PRESERVED",
                           "All inspection requirements still apply.")
    with vm.expect_revert("stale claim"):
        contract.adjudicate_claim("expires")

def test_preserved_scope_denies_without_nondeterministic_call(rig, monkeypatch):
    import genlayer.gl as sdk
    contract, vm, buyer, _, _ = rig
    add_incident(rig)
    file(rig, "inspection-claim", obligation="INSPECTION", text="Inspection paperwork was not provided.")

    def forbidden_prompt(*args, **kwargs):
        pytest.fail("preserved obligations must be denied before validator execution")

    monkeypatch.setattr(sdk.nondet, "exec_prompt", forbidden_prompt)
    vm.sender = buyer
    contract.adjudicate_claim("inspection-claim")
    record = json.loads(contract.get_claim("inspection-claim"))
    assert record["verdict"] == "OUT_OF_SCOPE"
    assert record["supporting_passage"] == "All inspection requirements still apply."
    assert contract.get_summary()["uses_remaining"] == 1
    assert contract.is_obligation_enforceable("incident-1", "INSPECTION")


def test_exhausted_use_denies_before_nondeterministic_call(rig, monkeypatch):
    import genlayer.gl as sdk
    contract, vm, buyer, _, _ = rig
    add_incident(rig, "first")
    file(rig, "first-claim", incident="first")
    vm.sender = buyer
    contract.adjudicate_claim("first-claim")
    assert contract.get_summary()["uses_remaining"] == 0

    add_incident(rig, "later", facts="A separate delivery arrived one day late after the courier rescheduled collection.")
    file(rig, "later-claim", incident="later")

    def forbidden_prompt(*args, **kwargs):
        pytest.fail("an exhausted waiver must be denied before validator execution")

    monkeypatch.setattr(sdk.nondet, "exec_prompt", forbidden_prompt)
    vm.sender = buyer
    contract.adjudicate_claim("later-claim")
    record = json.loads(contract.get_claim("later-claim"))
    assert record["verdict"] == "OUT_OF_SCOPE"
    assert record["supporting_passage"] == "when the carrier reschedules collection"
    assert contract.get_summary()["uses_remaining"] == 0
    assert contract.is_obligation_enforceable("later", "TIMELINESS")


def test_closed_claim_late_result_does_not_reserve_or_spend(rig):
    contract, vm, buyer, supplier, _ = rig
    add_incident(rig)
    file(rig, "abandoned")
    vm.sender = buyer
    contract.close_claim("abandoned")
    with vm.expect_revert("closed or already decided"):
        contract.adjudicate_claim("abandoned")
    assert contract.get_summary()["uses_remaining"] == 1
    assert json.loads(contract.get_claim("abandoned"))["status"] == "CLOSED"

def test_agreed_insufficient_evidence_is_a_verdict_not_protocol_failure(rig):
    contract, vm, buyer, supplier, _ = rig
    no_cause = "Delivery arrived one day late. Inspection documentation is missing; no agreed cause."
    add_incident(rig, facts=no_cause)
    file(rig, "unclear", text="There was a delay, cause unknown.")
    vm.sender = buyer
    contract.adjudicate_claim("unclear")
    record = json.loads(contract.get_claim("unclear"))
    assert record["verdict"] == "INSUFFICIENT"
    assert record["status"] == "DECIDED"
    assert contract.get_summary()["uses_remaining"] == 1

def test_numeric_lateness_is_deterministic_and_cannot_spend(rig):
    contract, vm, buyer, supplier, _ = rig
    add_incident(rig, late_days=3)
    file(rig, "three-days")
    vm.sender = buyer
    contract.adjudicate_claim("three-days")
    record = json.loads(contract.get_claim("three-days"))
    assert record["verdict"] == "OUT_OF_SCOPE"
    assert "late_days" not in record
    assert record["supporting_passage"] == "when the carrier reschedules collection"
    assert contract.get_summary()["uses_remaining"] == 1


def test_validator_accepts_different_valid_quotes_for_same_verdict():
    proposed = {
        "verdict": "COVERED",
        "waiver_quote": WAIVER,
        "facts_quote": FACTS,
        "reason": "The facts fit the delivery exception.",
    }
    review = {
        "verdict": "COVERED",
        "waiver_quote": "when the carrier reschedules collection",
        "facts_quote": "The courier moved the collection.",
        "proposal_supported": True,
        "reason": "The cited passages support the same decision.",
    }
    assert _validator_accepts(proposed, review, WAIVER, FACTS)


def test_validator_rejects_exact_but_unsupported_proposed_quotes():
    proposed = {
        "verdict": "COVERED",
        "waiver_quote": "All inspection requirements still apply.",
        "facts_quote": "Inspection documentation was missing.",
        "reason": "A valid excerpt can still be irrelevant to this duty.",
    }
    review = {
        "verdict": "COVERED",
        "waiver_quote": "when the carrier reschedules collection",
        "facts_quote": "The courier moved the collection.",
        "proposal_supported": False,
        "reason": "These passages do not support excusing the named duty.",
    }
    assert not _validator_accepts(proposed, review, WAIVER, FACTS)


def test_lateness_confirmation_must_match_frozen_structured_value(rig):
    contract, vm, buyer, supplier, _ = rig
    vm.sender = supplier
    contract.open_incident("late-conflict", FACTS, 3)
    vm.sender = buyer
    with vm.expect_revert("confirmed lateness"):
        contract.confirm_incident("late-conflict", FACTS, 1)
    record = json.loads(contract.get_incident("late-conflict"))
    assert record["supplier_confirmed"] is True
    assert record["buyer_confirmed"] is False
    assert record["late_days"] == 3
