"""Run the one-shot ordered Waiver Register proof against the deployed StudioNet contract."""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST_PATH = ROOT / "proof_manifest.json"
RECEIPTS_PATH = ROOT / "evidence" / "receipts.json"
CLI = ROOT / "artifacts" / "compat-cli" / "node_modules" / "genlayer" / "dist" / "index.js"
BUYER_ACCOUNT = "moment-grid-studionet"
SUPPLIER_ACCOUNT = "footnote-independent-studionet"
BUYER = "0xdb433ff614bdd1ece21aa97221c3e0a7ecf79c92"
SUPPLIER = "0xbc1a363b1427531fcb05d03ddf4d34e729011186"
INCIDENT = "incident-order-41"
FACTS = "The courier moved the collection. Delivery arrived one day after the due date. Inspection documentation was missing."
LATER_INCIDENT = "incident-later-delivery"
LATER_FACTS = (
    "For the separately identified later shipment, the courier moved collection to a later slot. "
    "It arrived one day after its scheduled date. Inspection records were attached."
)
TX_HEADER = re.compile(r"Write Transaction Hash:\s*(0x[0-9a-fA-F]{64})")
HASH_ONLY = re.compile(r"\b(0x[0-9a-fA-F]{64})\b")


def save_json(path: Path, value: object) -> None:
    fd, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def save_manifest(manifest: dict) -> None:
    save_json(MANIFEST_PATH, manifest)


def run_cli(args: list[str], timeout: int = 180) -> tuple[int, str]:
    result = subprocess.run([NODE, str(CLI), *args], cwd=ROOT, capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def result_text(output: str) -> str:
    if "Result:" not in output:
        raise RuntimeError("CLI output contains no Result block: " + output[-800:])
    value = output.split("Result:", 1)[1]
    value = re.split(r"\n(?:√|\[genlayer-js\])", value, maxsplit=1)[0]
    return value.strip()


def read_call(address: str, method: str, args: list[str] | None = None) -> str:
    command = ["call", address, method]
    if args:
        command += ["--args", *args]
    code, output = run_cli(command)
    if code:
        raise RuntimeError(f"Read call {method} failed: {output[-1200:]}")
    return result_text(output)


def parse_summary(raw: str) -> dict:
    uses = re.search(r"uses_remaining:\s*(\d+)", raw)
    order = re.search(r"order_id:\s*'([^']*)'", raw)
    revision = re.search(r"waiver_revision:\s*(\d+)", raw)
    if not (uses and order and revision):
        raise RuntimeError("Could not parse get_summary result: " + raw[-800:])
    return {"order_id": order.group(1), "uses_remaining": int(uses.group(1)),
            "waiver_revision": int(revision.group(1))}


def parse_claim(raw: str) -> dict:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        value = ast.literal_eval(raw)
        if isinstance(value, str):
            value = json.loads(value)
    if not isinstance(value, dict):
        raise RuntimeError("get_claim did not return a JSON object: " + raw[-800:])
    return value


def parse_bool(raw: str) -> bool:
    value = raw.strip().lower()
    if value == "true":
        return True
    if value == "false":
        return False
    raise RuntimeError("Expected boolean view result, got: " + raw)


def state_snapshot(address: str, incident_id: str, claim_id: str) -> dict:
    summary = parse_summary(read_call(address, "get_summary"))
    claim = parse_claim(read_call(address, "get_claim", [claim_id]))
    return {
        "summary": summary,
        "claim": claim,
        "timeliness_enforceable": parse_bool(read_call(
            address, "is_obligation_enforceable", [incident_id, "TIMELINESS"])),
        "inspection_enforceable": parse_bool(read_call(
            address, "is_obligation_enforceable", [incident_id, "INSPECTION"])),
    }


def ensure_account(name: str, address: str) -> None:
    code, output = run_cli(["account", "use", name])
    if code:
        raise RuntimeError(f"Could not select authorized account {name}: {output[-800:]}")
    code, accounts = run_cli(["account", "list"])
    if code or f"* {name} " not in accounts or address.lower() not in accounts.lower():
        raise RuntimeError(f"Active account verification failed for {name}: {accounts[-800:]}")


def append_receipt(record: dict) -> None:
    records = json.loads(RECEIPTS_PATH.read_text(encoding="utf-8")) if RECEIPTS_PATH.exists() else []
    records.append(record)
    save_json(RECEIPTS_PATH, records)


def submit_write(manifest: dict, address: str, stage: str, method: str,
                 account_name: str, account_address: str, args: list[str],
                 finalize: bool = False) -> str:
    ensure_account(account_name, account_address)
    entry = {"stage": stage, "method": method, "account": account_name,
             "status": "SUBMITTING", "tx": None}
    manifest.setdefault("transactions", []).append(entry)
    save_manifest(manifest)

    command = ["write", address, method, "--max-fee", "0.2gen", "--args", *args]
    node = shutil.which("node")
    proc = subprocess.Popen([node, str(CLI), *command], cwd=ROOT, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", bufsize=1)
    lines: list[str] = []
    tx_hash: str | None = None
    awaiting_hash = False
    for line in proc.stdout:
        lines.append(line)
        match = TX_HEADER.search(line)
        if "Write Transaction Hash:" in line:
            awaiting_hash = match is None
        elif awaiting_hash:
            match = HASH_ONLY.search(line)
            awaiting_hash = False
        if match and tx_hash is None:
            tx_hash = match.group(1)
            entry.update(status="SUBMITTED", tx=tx_hash)
            save_manifest(manifest)  # Hash is durable before the CLI begins polling.
            print(f"[{stage}] submitted {tx_hash}", flush=True)
    exit_code = proc.wait()
    transcript = "".join(lines)

    if not tx_hash:
        entry.update(status="FAILED_PRE_SUBMISSION", error=transcript[-2000:])
        save_manifest(manifest)
        append_receipt({"stage": stage, "tx_hash": None, "exit_code": exit_code,
                        "output": transcript})
        raise RuntimeError(f"{stage} failed before a transaction hash; not retrying.")

    if exit_code != 0:
        receipt_code, receipt_output = run_cli(["receipt", tx_hash], timeout=360)
        if "decided as UNDETERMINED" in transcript or "Finalized · Undetermined" in receipt_output:
            entry.update(status="FINALIZED_UNDETERMINED_NO_VALIDATOR_MAJORITY",
                         consensus_result="MAJORITY_DISAGREE", error=transcript[-2000:])
        else:
            entry.update(status="FAILED_EXECUTION_OR_CONSENSUS", error=transcript[-2000:])
        save_manifest(manifest)
        append_receipt({"stage": stage, "tx_hash": tx_hash, "exit_code": exit_code,
                        "output": transcript, "receipt_exit_code": receipt_code,
                        "finalized_receipt_output": receipt_output})
        raise RuntimeError(f"{stage} returned a failed receipt; it is preserved and will not be retried.")

    if "Write operation successfully executed" not in transcript:
        entry.update(status="UNCONFIRMED_CLI_RESULT", output_tail=transcript[-2000:])
        save_manifest(manifest)
        append_receipt({"stage": stage, "tx_hash": tx_hash, "exit_code": exit_code,
                        "output": transcript})
        raise RuntimeError(f"{stage} lacks a successful execution marker; inspect the saved receipt.")

    entry["status"] = "DECIDED_ACCEPTED"
    record = {"stage": stage, "tx_hash": tx_hash, "exit_code": exit_code,
              "consensus_status": "ACCEPTED", "output": transcript}
    if finalize:
        receipt_code, receipt_output = run_cli(["receipt", tx_hash], timeout=360)
        record["finalized_receipt_output"] = receipt_output
        if receipt_code or "Finalized · Accepted" not in receipt_output:
            entry.update(status="FINAL_RECEIPT_UNVERIFIED", final_receipt_error=receipt_output[-2000:])
            save_manifest(manifest)
            append_receipt(record)
            raise RuntimeError(f"{stage} did not produce a verified finalized accepted receipt; not retrying.")
        entry["status"] = "FINALIZED_ACCEPTED"
    save_manifest(manifest)
    append_receipt(record)
    print(f"[{stage}] {entry['status']}", flush=True)
    return tx_hash


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    global NODE
    NODE = shutil.which("node")
    if not NODE or not CLI.is_file():
        raise SystemExit("Node or the project-local GenLayer CLI is missing.")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    deployment = manifest.get("deployment", {})
    address = deployment.get("contract_address")
    if deployment.get("status") != "SUCCESS" or not address:
        raise SystemExit("Refusing live writes: a source-verified StudioNet deployment is required.")
    if manifest.get("transactions") or any(
        scenario.get("status") != "NOT_RUN"
        for scenario in manifest.get("live_scenarios", {}).values()
    ):
        raise SystemExit("Refusing duplicate live run: transaction or scenario evidence already exists.")

    code, network = run_cli(["network", "info"])
    if code or "alias: 'studionet'" not in network or "chainId: '61999'" not in network:
        raise SystemExit("Refusing live writes: active network is not verified StudioNet chain 61999.")
    _, initial = run_cli(["account", "list"])
    if (f"{BUYER_ACCOUNT} " not in initial or f"{SUPPLIER_ACCOUNT} " not in initial
            or BUYER.lower() not in initial.lower() or SUPPLIER.lower() not in initial.lower()):
        raise SystemExit("Refusing live writes: both authorized development accounts are not available.")

    initial_summary_raw = read_call(address, "get_summary")
    initial_summary = parse_summary(initial_summary_raw)
    if initial_summary != {"order_id": "41", "uses_remaining": 1, "waiver_revision": 1}:
        raise SystemExit(f"Unexpected initial live state: {initial_summary}; no write was sent.")
    if "id: 'TIMELINESS'" not in initial_summary_raw or "id: 'INSPECTION'" not in initial_summary_raw:
        raise SystemExit("The initial summary did not show both frozen obligations; no write was sent.")
    manifest["initial_live_state"] = {"summary": initial_summary}
    save_manifest(manifest)

    try:
        # The supplier opens immutable shared facts, then the buyer confirms the exact text.
        submit_write(manifest, address, "open_incident", "open_incident", SUPPLIER_ACCOUNT,
                     SUPPLIER, [INCIDENT, FACTS, "1"])
        submit_write(manifest, address, "confirm_incident", "confirm_incident", BUYER_ACCOUNT,
                     BUYER, [INCIDENT, FACTS, "1"])
        initial_obligations = {
            "timeliness_enforceable": parse_bool(read_call(address, "is_obligation_enforceable", [INCIDENT, "TIMELINESS"])),
            "inspection_enforceable": parse_bool(read_call(address, "is_obligation_enforceable", [INCIDENT, "INSPECTION"])),
        }
        if not all(initial_obligations.values()):
            raise RuntimeError("A confirmed incident did not begin with both obligations enforceable.")
        manifest["initial_live_state"].update({
            "incident_id": INCIDENT,
            "obligations": [
                {"id": "TIMELINESS", "enforceable": initial_obligations["timeliness_enforceable"]},
                {"id": "INSPECTION", "enforceable": initial_obligations["inspection_enforceable"]},
            ],
        })
        save_manifest(manifest)
        submit_write(manifest, address, "file_inspection_claim", "file_claim", SUPPLIER_ACCOUNT,
                     SUPPLIER, ["inspection-claim", INCIDENT, '"41"', "INSPECTION",
                                "Inspection paperwork was not supplied."])
        submit_write(manifest, address, "file_timeliness_claim", "file_claim", SUPPLIER_ACCOUNT,
                     SUPPLIER, ["timeliness-claim", INCIDENT, '"41"', "TIMELINESS",
                                "The courier shifted pickup to a later slot; delivery arrived one day behind schedule."])

        inspection = manifest["live_scenarios"]["inspection_out_of_scope"]
        inspection["before_read"] = state_snapshot(address, INCIDENT, "inspection-claim")
        if inspection["before_read"]["claim"].get("status") != "PENDING":
            raise RuntimeError("Inspection claim was not pending before adjudication; stopping.")
        save_manifest(manifest)
        inspection_tx = submit_write(manifest, address, "adjudicate_inspection", "adjudicate_claim",
                                      BUYER_ACCOUNT, BUYER, ["inspection-claim"], finalize=True)
        inspection["tx"] = inspection_tx
        inspection["after_read"] = state_snapshot(address, INCIDENT, "inspection-claim")
        assert inspection["after_read"]["claim"].get("verdict") == "OUT_OF_SCOPE"
        assert inspection["after_read"]["summary"]["uses_remaining"] == 1
        assert inspection["after_read"]["inspection_enforceable"] is True
        inspection["status"] = "SUCCESSFUL_ONCHAIN_OUT_OF_SCOPE"
        save_manifest(manifest)

        timeliness = manifest["live_scenarios"]["timeliness_covered"]
        timeliness["before_read"] = state_snapshot(address, INCIDENT, "timeliness-claim")
        if timeliness["before_read"]["summary"]["uses_remaining"] != 1:
            raise RuntimeError("Use count changed before timeliness adjudication; stopping.")
        save_manifest(manifest)
        time_tx = submit_write(manifest, address, "adjudicate_timeliness", "adjudicate_claim",
                               BUYER_ACCOUNT, BUYER, ["timeliness-claim"], finalize=True)
        timeliness["tx"] = time_tx
        timeliness["after_read"] = state_snapshot(address, INCIDENT, "timeliness-claim")
        assert timeliness["after_read"]["claim"].get("verdict") == "COVERED"
        assert timeliness["after_read"]["summary"]["uses_remaining"] == 0
        assert timeliness["after_read"]["timeliness_enforceable"] is False
        assert timeliness["after_read"]["inspection_enforceable"] is True
        timeliness["status"] = "SUCCESSFUL_ONCHAIN_COVERED"
        save_manifest(manifest)

        # A separate qualifying incident cannot reuse the exhausted exception.
        submit_write(manifest, address, "open_later_incident", "open_incident", SUPPLIER_ACCOUNT,
                     SUPPLIER, [LATER_INCIDENT, LATER_FACTS, "1"])
        submit_write(manifest, address, "confirm_later_incident", "confirm_incident", BUYER_ACCOUNT,
                     BUYER, [LATER_INCIDENT, LATER_FACTS, "1"])
        submit_write(manifest, address, "file_later_claim", "file_claim", SUPPLIER_ACCOUNT,
                     SUPPLIER, ["later-qualifying-claim", LATER_INCIDENT, '"41"', "TIMELINESS",
                                "The courier rescheduled pickup and the delivery arrived one day late."])
        exhausted = manifest["live_scenarios"]["later_delivery_exhausted_use"]
        exhausted["before_read"] = state_snapshot(address, LATER_INCIDENT, "later-qualifying-claim")
        if exhausted["before_read"]["summary"]["uses_remaining"] != 0:
            raise RuntimeError("The initial covered claim did not exhaust the waiver; stopping.")
        save_manifest(manifest)
        later_tx = submit_write(manifest, address, "adjudicate_later_claim", "adjudicate_claim",
                                BUYER_ACCOUNT, BUYER, ["later-qualifying-claim"], finalize=True)
        exhausted["tx"] = later_tx
        exhausted["after_read"] = state_snapshot(address, LATER_INCIDENT, "later-qualifying-claim")
        assert exhausted["after_read"]["claim"].get("verdict") == "OUT_OF_SCOPE"
        assert exhausted["after_read"]["summary"]["uses_remaining"] == 0
        assert exhausted["after_read"]["timeliness_enforceable"] is True
        exhausted["status"] = "SUCCESSFUL_ONCHAIN_EXHAUSTED_USE_DENIAL"
        manifest["final_live_state"] = exhausted["after_read"]
        save_manifest(manifest)
        print("Ordered StudioNet live scenarios verified.", flush=True)
    finally:
        ensure_account(BUYER_ACCOUNT, BUYER)


if __name__ == "__main__":
    main()
