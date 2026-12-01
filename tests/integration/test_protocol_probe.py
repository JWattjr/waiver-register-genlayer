"""Read-only Studio protocol probe; chooses compatible client lines before any retry."""
import importlib.metadata
import json
from pathlib import Path

from gltest.clients import get_gl_client

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "proof_manifest.json"


def test_studionet_fee_protocol_probe():
    response = get_gl_client().provider.make_request("sim_getFeeConfig", [])
    if response.get("result") is not None:
        protocol = "V06_FEE_API_PRESENT"
    elif response.get("error", {}).get("code") == -32601:
        protocol = "LEGACY_FEE_API_ABSENT"
    else:
        protocol = "UNKNOWN"
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["network_probe"] = {
        "network": "studionet",
        "method": "sim_getFeeConfig",
        "protocol": protocol,
        "sdk_version": importlib.metadata.version("genlayer-py"),
        "read_only": True,
        "response_class": ("result" if response.get("result") is not None
                           else "method_not_found" if response.get("error", {}).get("code") == -32601
                           else "other_error"),
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["network_probe"]))
