"""Compare and install the release libraries produced by Lime CI."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from shutil import copyfile


NATIVE_EXTENSIONS = {".ndll", ".hdll", ".dll", ".so", ".a"}
PLATFORMS = ("Android", "Linux", "Linux64", "Mac64", "MacArm64", "Windows", "Windows64", "iPhone")


def payload_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as library:
        for chunk in iter(lambda: library.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def release_payloads(root: Path, require_output: bool) -> dict[str, str]:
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


def install_platform(archive: Path, platform: str) -> None:
    source = archive / f"{platform}-NDLL"
    if not source.is_dir():
        return

    destination = Path("ndll", platform)
    current = release_payloads(destination, False)
    for name, digest in release_payloads(source, True).items():
        if current.get(name) == digest:
            continue

        checksum = source / f"{name}.hash"
        checked_in_checksum = destination / f"{name}.hash"
        if not checksum.is_file() and checked_in_checksum.exists():
            raise SystemExit(f"Missing checksum for {source / name}")

        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(source / name, target)
        if checksum.is_file():
            copyfile(checksum, checked_in_checksum)
        print(f"Updated {target}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for name in ("snapshot", "compare"):
        commands.add_parser(name).add_argument("platforms", choices=PLATFORMS, nargs="+")
    install = commands.add_parser("install")
    install.add_argument("artifacts", type=Path)
    install.add_argument("platforms", choices=PLATFORMS, nargs="+")
    arguments = parser.parse_args()

    if arguments.mode == "install":
        for platform in arguments.platforms:
            install_platform(arguments.artifacts, platform)
        return

    snapshot_path = Path(os.environ["RUNNER_TEMP"], "lime-ndll-snapshot.json")
    if arguments.mode == "snapshot":
        snapshots = {platform: release_payloads(Path("ndll", platform), False) for platform in arguments.platforms}
        snapshot_path.write_text(json.dumps(snapshots), encoding="utf-8")
        return

    snapshots = json.loads(snapshot_path.read_text(encoding="utf-8"))
    results = {}
    for platform in arguments.platforms:
        current = release_payloads(Path("ndll", platform), True)
        previous = snapshots[platform]
        changed = [name for name, digest in current.items() if previous.get(name) != digest]
        print(f"{platform}: " + (", ".join(changed) if changed else "native payloads unchanged"))
        results[platform.lower()] = "true" if changed else "false"

    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as outputs:
        for name, changed in results.items():
            outputs.write(f"{name}={changed}\n")


if __name__ == "__main__":
    main()
