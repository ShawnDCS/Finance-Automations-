"""Credentials - the only place the pipeline gets secrets from.

Lookup order for a secret called e.g. "sap_password":
  1. Environment variable SAPRPT_SAP_PASSWORD   (servers / schedulers / CI)
  2. OS keychain via `keyring`                  (macOS Keychain, Windows Credential Manager)

Secrets are never read from settings.json, never written to logs, never committed to Git.

Command line:
  python -m src.credentials set sap_password      # prompts, input hidden
  python -m src.credentials check                 # which required secrets are present
  python -m src.credentials delete sap_password
"""
import getpass
import json
import os
import sys
from pathlib import Path

SERVICE = "sap-report-automation"
ROOT = Path(__file__).resolve().parents[1]


def _keyring():
    try:
        import keyring
        return keyring
    except ImportError:
        return None


def get_secret(name: str) -> str:
    value = os.environ.get(f"SAPRPT_{name.upper()}")
    if not value and (kr := _keyring()):
        value = kr.get_password(SERVICE, name)
    if not value:
        raise RuntimeError(
            f"Missing credential '{name}'. Store it once with:\n"
            f"    python -m src.credentials set {name}\n"
            f"or set the environment variable SAPRPT_{name.upper()}.")
    return value


def has_secret(name: str) -> bool:
    try:
        get_secret(name)
        return True
    except RuntimeError:
        return False


def required_secrets(settings: dict) -> list:
    """Which secrets the configured source needs. The mock/file source needs none."""
    return list(settings.get("source", {}).get("secrets", []))


def _cli():
    if len(sys.argv) < 2 or sys.argv[1] not in ("set", "check", "delete"):
        print(__doc__)
        return 2
    kr = _keyring()
    cmd = sys.argv[1]
    if cmd == "check":
        settings = json.loads((ROOT / "config" / "settings.json").read_text())
        names = required_secrets(settings) + sys.argv[2:]
        if not names:
            print("The configured source needs no credentials (source.secrets is empty).")
            return 0
        missing = [n for n in names if not has_secret(n)]
        for n in names:
            print(f"  [{'missing' if n in missing else 'OK'}] {n}")
        return 1 if missing else 0
    if not kr:
        print("keyring is not installed: pip install keyring")
        return 2
    if len(sys.argv) < 3:
        print(f"Usage: python -m src.credentials {cmd} <name>")
        return 2
    name = sys.argv[2]
    if cmd == "set":
        value = getpass.getpass(f"Value for '{name}' (input hidden): ")
        if not value:
            print("Nothing entered, not saved.")
            return 1
        kr.set_password(SERVICE, name, value)
        print(f"Saved '{name}' to the OS keychain (service '{SERVICE}').")
    elif cmd == "delete":
        try:
            kr.delete_password(SERVICE, name)
            print(f"Deleted '{name}'.")
        except Exception as e:  # noqa: BLE001
            print(f"Could not delete '{name}': {e}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
