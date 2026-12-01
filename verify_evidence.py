"""Read-only proof-manifest and source-hash check; never submits transactions."""
import hashlib, json
from pathlib import Path

root = Path(__file__).resolve().parent
manifest = json.loads((root / "proof_manifest.json").read_text(encoding="utf-8"))
source_hash = hashlib.sha256((root / "contracts" / "waiver_register.py").read_bytes()).hexdigest()
assert manifest.get("source_sha256") == source_hash, "source hash does not match manifest"
deployment = manifest["deployment"]
if deployment["status"] == "SUCCESS":
    assert deployment["contract_address"] and deployment["explorer_contract_url"]
    assert deployment["execution_success_verified"] and deployment["explorer_address_network_verified"]
elif deployment["status"] == "FAILED_PRE_CONSENSUS_EVM_REVERT":
    assert deployment["deployment_tx"] and deployment["receipt_status"] == 0
print(json.dumps({"read_only": True, "source_sha256": source_hash,
    "deployment_status": deployment["status"],
    "live_scenario_statuses": {k: v["status"] for k, v in manifest["live_scenarios"].items()}}, indent=2))