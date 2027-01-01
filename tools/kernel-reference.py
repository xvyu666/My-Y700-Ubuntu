#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare files to the Y700 reference build. Read-only and offline."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import platform
import sys

REFERENCE = Path(__file__).resolve().parents[1]/"kernel/reference.json"


def digest(stream):
    h = hashlib.sha256()
    while chunk := stream.read(1024*1024):
        h.update(chunk)
    return h.hexdigest()


def sha(path):
    with path.open("rb") as stream:
        return digest(stream)


def module_summary(root):
    index = hashlib.sha256()
    count = 0
    directory = root/"kernel"
    if not directory.is_dir():
        raise FileNotFoundError(directory)
    modules = sorted((p.relative_to(root).as_posix(), p) for p in directory.rglob("*.ko"))
    for name, p in modules:
        index.update(f"{sha(p)}  {name}\n".encode())
        count += 1
    return count, index.hexdigest()


def compare_files(root, hashes):
    return {name: "missing" if not (root/name).is_file() else
            "match" if sha(root/name) == expected else "different"
            for name, expected in hashes.items()}


def running(ref):
    if platform.system() != "Linux":
        raise ValueError("Run --running on the Linux tablet")
    release = platform.release()
    result = {"release": "match" if release == ref["release"] else "different"}
    if result["release"] != "match":
        return result
    config = Path("/proc/config.gz")
    if config.is_file():
        with gzip.open(config,"rb") as stream:
            result["config"] = ("match" if digest(stream) == ref["outputs_sha256"]["kernel.config"]
                                else "different")
    else:
        result["config"] = "missing"
    count, index = module_summary(Path("/usr/lib/modules")/release)
    result["module_count"] = "match" if count == ref["modules_count"] else "different"
    result["module_files"] = "match" if index == ref["modules_index_sha256"] else "different"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--recipe", type=Path, help="pkgbuilds/linux-tb321fu directory")
    options.add_argument("--package", type=Path, help="original community package")
    options.add_argument("--linux-source", type=Path, help="original linux-7.2.6.tar.xz")
    options.add_argument("--outputs", type=Path, help="directory with Image, CSOT dtb and kernel.config")
    options.add_argument("--running", action="store_true", help="check release, config and module files")
    args = parser.parse_args()
    try:
        ref = json.loads(REFERENCE.read_text(encoding="utf8"))
        if args.recipe:
            result = compare_files(args.recipe,ref["recipe_sha256"])
            for p in args.recipe.glob("09[0-9][0-9]-*.patch"):
                result.setdefault(p.name,"unexpected")
        elif args.package:
            result = {"package":"match" if sha(args.package)==ref["package_sha256"] else "different"}
        elif args.linux_source:
            result = {"source":"match" if sha(args.linux_source)==ref["linux_tar_xz_sha256"] else "different"}
        elif args.outputs:
            result = compare_files(args.outputs,ref["outputs_sha256"])
        else:
            result = running(ref)
    except (OSError, ValueError, EOFError) as exc:
        print(json.dumps({"status":"error","reason":str(exc)}))
        return 2
    ok = all(x == "match" for x in result.values())
    print(json.dumps({"status":"match" if ok else "review","checks":result},indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
