"""Deploy once with the locally managed GenLayer CLI, journaling the hash before polling."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "proof_manifest.json"
RECEIPTS = ROOT / "evidence" / "receipts.json"
CLI = ROOT / "artifacts" / "compat-cli" / "node_modules" / "genlayer" / "dist" / "index.js"
BUYER = "0xdb433ff614bdd1ece21aa97221c3e0a7ecf79c92"
SUPPLIER = "0xbc1a363b1427531fcb05d03ddf4d34e729011186"
TX_RE = re.compile(r"Deployment Transaction Hash:\s*(0x[0-9a-fA-F]{64})")
HASH_RE = re.compile(r"\b(0x[0-9a-fA-F]{64})\b")
ADDRESS_RE = re.compile(r"['\"]?Contract Address['\"]?\s*:\s*['\"]?(0x[0-9a-fA-F]{40})")


def save_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, indent=2)
            stream.write("\n")
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def save_manifest(manifest: dict) -> None:
    save_json(MANIFEST, manifest)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not CLI.is_file():
        raise SystemExit(f"Fee-aware CLI is missing: {CLI}")
    node = shutil.which("node")
    if not node:
        raise SystemExit("node is not on PATH")

    cli_prefix = [node, str(CLI)]
    network = subprocess.run(cli_prefix + ["network", "info"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace")
    if network.returncode or "alias: 'studionet'" not in network.stdout:
        raise SystemExit("Refusing to deploy: active GenLayer network is not verified as StudioNet")
    accounts = subprocess.run(cli_prefix + ["account", "list"], capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    if accounts.returncode or "* moment-grid-studionet " not in accounts.stdout:
        raise SystemExit("Refusing to deploy: expected buyer wallet is not the active account")

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    source = ROOT / "contracts" / "waiver_register.py"
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    attempt = {
        "status": "SUBMITTING",
        "tx": None,
        "receipt_status": None,
        "stage": "fee-aware StudioNet deployment via CLI 0.40.3",
        "fee_quote_wei": "100000000000010352",
        "max_fee_wei": "200000000000000000",
    }
    manifest.setdefault("deployment_attempts", []).append(attempt)
    save_manifest(manifest)

    waiver = (
        "For order 41, we will accept one delivery up to two days late when the carrier "
        "reschedules collection. All inspection requirements still apply."
    )
    args = [
        "deploy", "--contract", str(source), "--args",
        BUYER, SUPPLIER, '\"41\"', "TIMELINESS", "Delivery arrives by the due date.",
        "INSPECTION", "Inspection records accompany the shipment.", waiver,
        "WAIVABLE", "when the carrier reschedules collection", "PRESERVED",
        "All inspection requirements still apply.", "1798761600", "2", "1", "--max-fee", "0.2gen",
    ]
    process = subprocess.Popen(cli_prefix + args, cwd=ROOT, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                               errors="replace", bufsize=1)
    output: list[str] = []
    tx_hash = None
    awaiting_hash_line = False
    for line in process.stdout:
        output.append(line)
        print(line, end="", flush=True)
        match = TX_RE.search(line)
        if "Deployment Transaction Hash:" in line:
            awaiting_hash_line = match is None
        elif awaiting_hash_line and match is None:
            match = HASH_RE.search(line)
            awaiting_hash_line = False
        if match and tx_hash is None:
            tx_hash = match.group(1)
            attempt.update(status="SUBMITTED", tx=tx_hash)
            manifest["deployment"].update(
                status="SUBMITTED", deployment_tx=tx_hash, receipt_status=None,
                contract_address=None, explorer_contract_url=None,
                execution_success_verified=False, explorer_address_network_verified=False,
                network="studionet",
            )
            manifest["network_attempt"] = {
                "stage": "deployment submitted",
                "tx": tx_hash,
                "fee_quote_wei": attempt["fee_quote_wei"],
                "max_fee_wei": attempt["max_fee_wei"],
            }
            save_manifest(manifest)

    exit_code = process.wait()
    transcript = "".join(output)
    records = json.loads(RECEIPTS.read_text(encoding="utf-8")) if RECEIPTS.exists() else []
    records.append({"stage": "deployment_cli", "tx_hash": tx_hash,
                    "exit_code": exit_code, "output": transcript})
    save_json(RECEIPTS, records)

    if exit_code:
        if "leader execution result: FINISHED_WITH_ERROR" in transcript:
            attempt.update(status="FAILED_FINALIZED_GVM_EXECUTION", receipt_status=None,
                           stage="Finalized GenLayer receipt; contract constructor TypeError",
                           error=transcript[-2000:])
            receipt_stage = "FINALIZED · ACCEPTED; GenVM execution failed; no contract deployed"
            network_stage = "finalized GenLayer execution failure"
        else:
            attempt.update(status="FAILED_PRE_CONSENSUS_EVM_REVERT" if tx_hash else "FAILED_PRE_SUBMISSION",
                           receipt_status=0 if tx_hash else None, error=transcript[-2000:])
            receipt_stage = "EVM submission; no GenLayer receipt" if tx_hash else "CLI pre-submit failure"
            network_stage = "deployment submission"
        manifest["deployment"].update(
            status=attempt["status"], deployment_tx=tx_hash,
            receipt_status=attempt["receipt_status"], receipt_stage=receipt_stage,
            execution_success_verified=False,
        )
        manifest["network_attempt"] = {"stage": network_stage, "tx": tx_hash,
                                        "error": transcript[-2000:], "evm_receipt_status": attempt["receipt_status"]}
        save_manifest(manifest)
        return exit_code

    address_match = ADDRESS_RE.search(transcript)
    if not address_match:
        attempt.update(status="SUCCESS_ADDRESS_PENDING_VERIFICATION", tx=tx_hash)
        manifest["deployment"].update(status=attempt["status"], deployment_tx=tx_hash,
                                      execution_success_verified=True)
    else:
        address = address_match.group(1)
        attempt.update(status="DEPLOYED_SOURCE_UNVERIFIED", contract_address=address)
        manifest["source_sha256"] = source_hash
        manifest["deployment"].update(status="DEPLOYED_SOURCE_UNVERIFIED", deployment_tx=tx_hash,
                                      contract_address=address, execution_success_verified=True,
                                      source_revision=source_hash, network="studionet")
    save_manifest(manifest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
