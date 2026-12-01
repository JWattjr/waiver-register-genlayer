import json
import pytest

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
        "Inspection records accompany the shipment.", WAIVER, EXPIRY, 2, 1)
    import genlayer.gl as sdk
    def prompt(text, **kwargs):
        payload = json.loads(text[text.rfind("\n") + 1:])
        if payload["obligation_id"] == "INSPECTION":
            verdict, quote, reason = "OUT_OF_SCOPE", "All inspection requirements still apply.", "The exception preserves inspection duties."
        elif "no agreed cause" in payload["incident_facts"]:
            verdict, quote, reason = "INSUFFICIENT", "when the carrier reschedules collection", "Agreed facts do not identify a cause."
        else:
            verdict, quote, reason = "COVERED", "when the carrier reschedules collection", "The courier moved pickup to a later slot, a paraphrase of rescheduled collection."
        fact_quote = "The courier moved the collection." if "The courier moved the collection." in payload["incident_facts"] else payload["incident_facts"]
        return {"verdict": verdict, "waiver_quote": quote, "facts_quote": fact_quote, "reason": reason}
    monkeypatch.setattr(sdk.nondet, "exec_prompt", prompt)
    return contract, direct_vm, direct_alice, direct_bob, direct_charlie

def add_incident(rig, key="incident-1", facts=FACTS):
    contract, vm, buyer, supplier, _ = rig
    vm.sender = supplier
    contract.open_incident(key, facts)
    vm.sender = buyer
    contract.confirm_incident(key, facts)

def file(rig, claim, incident="incident-1", order=ORDER, obligation="TIMELINESS", text="Carrier collection was moved; delivery arrived a day late.", days=1, caller=None):
    contract, vm, buyer, supplier, _ = rig
    vm.sender = caller or supplier
    contract.file_claim(claim, incident, order, obligation, text, days)

def test_featured_ordered_walkthrough(rig):
    contract, vm, buyer, supplier, _ = rig
    add_incident(rig)
    file(rig, "inspection-claim", obligation="INSPECTION", text="Inspection paperwork was not provided.")
    file(rig, "timeliness-claim")
    assert json.loads(contract.get_claim("inspection-claim"))["status"] == "PENDING"
    assert json.loads(contract.get_claim("timeliness-claim"))["status"] == "PENDING"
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
        contract.revise_waiver(WAIVER, EXPIRY, 2, 1)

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
    contract.revise_waiver(WAIVER + " Revised.", EXPIRY, 2, 1)
    with vm.expect_revert("stale claim"):
        contract.adjudicate_claim("expires")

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
    add_incident(rig)
    file(rig, "three-days", days=3)
    vm.sender = buyer
    contract.adjudicate_claim("three-days")
    assert json.loads(contract.get_claim("three-days"))["verdict"] == "OUT_OF_SCOPE"
    assert contract.get_summary()["uses_remaining"] == 1
