"""Decide which platform artifacts contain newly built Lime libraries."""

import argparse
import hashlib
import json
import os
from pathlib import Path


NATIVE_EXTENSIONS = {".ndll", ".hdll", ".dll", ".so", ".a"}


def payload_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as library:
        for chunk in iter(lambda: library.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def release_payloads(platform: str, require_output: bool) -> dict[str, str]:
    root = Path("ndll", platform)
    payloads = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file() or path.suffix not in NATIVE_EXTENSIONS:
            continue
        if "-debug" in path.stem:
            continue
        if path.stat().st_size == 0:
            if require_output:
                raise SystemExit(f"Empty native output: {path}")
            continue
        payloads[path.relative_to(root).as_posix()] = payload_hash(path)
    if require_output and not payloads:
        raise SystemExit(f"No native output found in {root}")
    return payloads


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("snapshot", "compare"))
    parser.add_argument("platforms", nargs="+")
    arguments = parser.parse_args()
    snapshot_path = Path(os.environ["RUNNER_TEMP"], "lime-ndll-snapshot.json")
    if arguments.mode == "snapshot":
        snapshots = {platform: release_payloads(platform, False) for platform in arguments.platforms}
        snapshot_path.write_text(json.dumps(snapshots), encoding="utf-8")
        return

    snapshots = json.loads(snapshot_path.read_text(encoding="utf-8"))
    results = {}
    for platform in arguments.platforms:
        current = release_payloads(platform, True)
        previous = snapshots[platform]
        changed = [name for name, digest in current.items() if previous.get(name) != digest]
        print(f"{platform}: " + (", ".join(changed) if changed else "native payloads unchanged"))
        results[platform.lower()] = "true" if changed else "false"

    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as outputs:
        for name, changed in results.items():
            outputs.write(f"{name}={changed}\n")


if __name__ == "__main__":
    main()
