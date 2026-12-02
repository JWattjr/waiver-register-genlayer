"""Single-run StudioNet deployment and ordered live proof with hashes persisted before polling."""
import base64
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from gltest import get_contract_factory
from gltest.accounts import get_accounts
from gltest.assertions import tx_execution_succeeded
from gltest.types import TransactionStatus
from gltest.utils import extract_contract_address
from gltest.clients import get_gl_client

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "proof_manifest.json"
RECEIPTS_PATH = ROOT / "evidence" / "receipts.json"
WAIVER = "For order 41, we will accept one delivery up to two days late when the carrier reschedules collection. All inspection requirements still apply."
FACTS = "The courier moved the collection. Delivery arrived one day after the due date. Inspection documentation was missing."
EXPIRY = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp())
FEE_OPTIONS = {
    "leaderTimeunitsAllocation": 125,
    "validatorTimeunitsAllocation": 250,
    "executionBudgetPerRound": 786_500,
    "totalMessageFees": 0,
    "appealRounds": 1,
    "rotations": [1, 1],
}


def fee_options(estimate):
    """Pass the exact quote fields required by fee-charging Studio releases."""
    return {
        "distribution": estimate["distribution"],
        "feeValue": estimate["feeValue"],
        **({"messageAllocations": estimate["messageAllocations"]}
           if estimate.get("messageAllocations") is not None else {}),
    }


def load_manifest():
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def save_manifest(manifest):
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def save_receipt(stage, tx_hash, receipt):
    RECEIPTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    records = json.loads(RECEIPTS_PATH.read_text(encoding="utf-8")) if RECEIPTS_PATH.exists() else []
    records.append({"stage": stage, "tx_hash": str(tx_hash), "receipt": receipt})
    RECEIPTS_PATH.write_text(json.dumps(records, indent=2, default=str) + "\n", encoding="utf-8")


def deploy_and_record(factory, client, account, args, manifest):
    try:
        estimate = client.estimate_transaction_fees(FEE_OPTIONS)
        manifest["deployment_fee_estimate"] = fee_options(estimate)
        save_manifest(manifest)
        tx_hash = client.deploy_contract(code=factory.contract_code, args=args, account=account,
                                         fees=fee_options(estimate))
    except Exception as exc:
        match = re.search(r"0x[0-9a-fA-F]{64}", str(exc))
        if match:
            manifest["deployment"]["deployment_tx"] = match.group(0)
            manifest["deployment"]["receipt_status"] = 0
        manifest["deployment"]["status"] = "FAILED_EVM_SUBMISSION"
        manifest["network_attempt"] = {"stage": "deployment submission", "error": str(exc)}
        save_manifest(manifest)
        raise

    # Persist the hash before waiting for the GenLayer lifecycle receipt.
    manifest["deployment"].update(status="SUBMITTED", deployment_tx=str(tx_hash), network="studionet")
    save_manifest(manifest)
    try:
        receipt = client.wait_for_transaction_receipt(
            transaction_hash=tx_hash, status=TransactionStatus.FINALIZED, interval=3000, retries=50
        )
    except Exception as exc:
        manifest["deployment"].update(status="POLL_FAILED", poll_error=str(exc))
        save_manifest(manifest)
        raise

    save_receipt("deployment", tx_hash, receipt)
    if not tx_execution_succeeded(receipt):
        manifest["deployment"].update(status="FINALIZED_EXECUTION_FAILURE", execution_success_verified=False)
        save_manifest(manifest)
        raise AssertionError("Deployment finalized without execution success; receipt preserved.")

    address = str(extract_contract_address(receipt))
    manifest["deployment"].update(status="DEPLOYED_SOURCE_UNVERIFIED", contract_address=address,
                                  explorer_contract_url=f"https://explorer-studio.genlayer.com/address/{address}",
                                  execution_success_verified=True)
    save_manifest(manifest)
    return address


def submit_write(client, contract, account, stage, args, manifest):
    try:
        estimate = client.estimate_transaction_fees_for_write(
            address=contract.address, function_name=stage, account=account,
            args=args, options=FEE_OPTIONS,
        )
        manifest.setdefault("fee_estimates", []).append({
            "stage": stage, **fee_options(estimate)
        })
        save_manifest(manifest)
        tx_hash = client.write_contract(address=contract.address, function_name=stage,
                                        account=account, args=args, fees=fee_options(estimate))
    except Exception as exc:
        match = re.search(r"0x[0-9a-fA-F]{64}", str(exc))
        if match:
            tx = match.group(0)
            manifest.setdefault("transactions", []).append({"stage": stage, "tx": tx, "status": "FAILED_EVM_SUBMISSION"})
            save_receipt(stage + "_submission_error", tx, {"error": str(exc)})
        save_manifest(manifest)
        raise

    # Persist the hash before waiting for the GenLayer lifecycle receipt.
    manifest.setdefault("transactions", []).append({"stage": stage, "tx": str(tx_hash), "status": "SUBMITTED"})
    save_manifest(manifest)
    receipt = client.wait_for_transaction_receipt(
        transaction_hash=tx_hash, status=TransactionStatus.FINALIZED, interval=3000, retries=50
    )
    save_receipt(stage, tx_hash, receipt)
    if not tx_execution_succeeded(receipt):
        manifest["transactions"][-1]["status"] = "FINALIZED_EXECUTION_FAILURE"
        save_manifest(manifest)
        raise AssertionError(f"{stage} finalized with execution failure; receipt preserved.")
    manifest["transactions"][-1]["status"] = "SUCCESS"
    save_manifest(manifest)
    return receipt


def summary(contract):
    return contract.get_summary().call()


def claim(contract, claim_id):
    return json.loads(contract.get_claim(claim_id).call())


def state_snapshot(contract, incident_id, claim_id):
    return {
        "summary": summary(contract),
        "claim": claim(contract, claim_id),
        "timeliness_enforceable": contract.is_obligation_enforceable(incident_id, "TIMELINESS").call(),
        "inspection_enforceable": contract.is_obligation_enforceable(incident_id, "INSPECTION").call(),
    }


def test_studionet_ordered_live_scenarios():
    accounts = get_accounts()
    assert len(accounts) >= 2, "Two configured development signers are required."
    buyer, supplier = accounts[0], accounts[1]
    factory = get_contract_factory("WaiverRegister")
    client = get_gl_client()
    manifest = load_manifest()
    source = ROOT / "contracts" / "waiver_register.py"
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest["source_sha256"] = source_hash
    manifest["network"] = "studionet"
    manifest.setdefault("live_scenarios", {})

    old_tx = manifest.get("deployment", {}).get("deployment_tx")
    if old_tx:
        manifest.setdefault("deployment_attempts", []).append({
            "status": manifest["deployment"].get("status"), "tx": old_tx,
            "receipt_status": manifest["deployment"].get("receipt_status"),
            "stage": manifest["deployment"].get("receipt_stage", "previous recorded attempt")
        })
        save_manifest(manifest)

    contract_address = deploy_and_record(factory, client, buyer, [
        buyer.address, supplier.address, "41", "TIMELINESS", "Delivery arrives by the due date.",
        "INSPECTION", "Inspection records accompany the shipment.", WAIVER,
        "WAIVABLE", "when the carrier reschedules collection", "PRESERVED",
        "All inspection requirements still apply.", EXPIRY, 2, 1
    ], manifest)
    contract = factory.build_contract(contract_address, account=buyer)

    response = client.provider.make_request("gen_getContractCode", [{"address": contract_address}])
    deployed_bytes = base64.b64decode(response["result"], validate=True)
    deployed_hash = hashlib.sha256(deployed_bytes).hexdigest()
    assert deployed_bytes == source.read_bytes(), "Deployed source differs from the reviewed local revision."
    manifest["deployment"].update(status="SUCCESS", source_revision=source_hash,
                                  deployed_source_sha256=deployed_hash, source_match_verified=True)
    save_manifest(manifest)

    supplier_contract = contract.connect(supplier)
    incident_id = "incident-order-41"
    submit_write(client, supplier_contract, supplier, "open_incident", [incident_id, FACTS, 1], manifest)
    submit_write(client, contract, buyer, "confirm_incident", [incident_id, FACTS, 1], manifest)
    submit_write(client, supplier_contract, supplier, "file_claim",
                 ["inspection-claim", incident_id, "41", "INSPECTION",
                  "Inspection paperwork was not supplied."], manifest)
    submit_write(client, supplier_contract, supplier, "file_claim",
                 ["timeliness-claim", incident_id, "41", "TIMELINESS",
                  "The courier shifted the pickup to a later slot; delivery arrived one day behind schedule."], manifest)

    inspection = manifest["live_scenarios"]["inspection_out_of_scope"]
    inspection["before_read"] = state_snapshot(contract, incident_id, "inspection-claim")
    save_manifest(manifest)
    submit_write(client, contract, buyer, "adjudicate_claim", ["inspection-claim"], manifest)
    inspection["after_read"] = state_snapshot(contract, incident_id, "inspection-claim")
    assert inspection["after_read"]["claim"]["verdict"] == "OUT_OF_SCOPE"
    assert inspection["after_read"]["summary"]["uses_remaining"] == 1
    assert inspection["after_read"]["inspection_enforceable"] is True
    inspection["status"] = "SUCCESSFUL_ONCHAIN_OUT_OF_SCOPE"
    save_manifest(manifest)

    timeliness = manifest["live_scenarios"]["timeliness_covered"]
    timeliness["before_read"] = state_snapshot(contract, incident_id, "timeliness-claim")
    save_manifest(manifest)
    submit_write(client, contract, buyer, "adjudicate_claim", ["timeliness-claim"], manifest)
    timeliness["after_read"] = state_snapshot(contract, incident_id, "timeliness-claim")
    assert timeliness["after_read"]["claim"]["verdict"] == "COVERED"
    assert timeliness["after_read"]["summary"]["uses_remaining"] == 0
    assert timeliness["after_read"]["timeliness_enforceable"] is False
    assert timeliness["after_read"]["inspection_enforceable"] is True
    timeliness["status"] = "SUCCESSFUL_ONCHAIN_COVERED"
    save_manifest(manifest)

    later_id = "incident-later-delivery"
    later_facts = "For the separately identified later shipment, the courier moved collection to a later slot. It arrived one day after its scheduled date. Inspection records were attached."
    submit_write(client, supplier_contract, supplier, "open_incident", [later_id, later_facts, 1], manifest)
    submit_write(client, contract, buyer, "confirm_incident", [later_id, later_facts, 1], manifest)
    submit_write(client, supplier_contract, supplier, "file_claim",
                 ["later-qualifying-claim", later_id, "41", "TIMELINESS",
                  "The courier rescheduled pickup and the delivery arrived one day late."], manifest)

    exhausted = manifest["live_scenarios"]["later_delivery_exhausted_use"]
    exhausted["before_read"] = {"summary": summary(contract),
                                "claim": claim(contract, "later-qualifying-claim")}
    save_manifest(manifest)
    submit_write(client, contract, buyer, "adjudicate_claim", ["later-qualifying-claim"], manifest)
    exhausted["after_read"] = {"summary": summary(contract),
                               "claim": claim(contract, "later-qualifying-claim")}
    assert exhausted["after_read"]["claim"]["verdict"] == "OUT_OF_SCOPE"
    assert exhausted["after_read"]["summary"]["uses_remaining"] == 0
    exhausted["status"] = "SUCCESSFUL_ONCHAIN_EXHAUSTED_USE_DENIAL"
    save_manifest(manifest)
