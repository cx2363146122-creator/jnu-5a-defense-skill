#!/usr/bin/env python3
"""Validate final slide manifest paths, SHA-256 digests and approval states."""
import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

REQUIRED = {"page","version","status","path","sha256","speech_version","confirmed_by"}

def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()

def check(manifest, root, speech_version=None, require_locked=False):
    root = root.resolve()
    errors, rows, seen = [], [], set()
    with manifest.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not REQUIRED.issubset(reader.fieldnames or ()):
            raise ValueError("Missing columns: " + ", ".join(sorted(REQUIRED-set(reader.fieldnames or ()))))
        for line, row in enumerate(reader, 2):
            if not any((v or "").strip() for v in row.values() if isinstance(v,str)):
                continue
            prefix = f"line {line}: "
            try:
                page = int(row["page"])
                if page <= 0: raise ValueError
            except (ValueError,TypeError):
                errors.append(prefix+"page must be positive integer")
                continue
            rows.append(page)
            if not (row["version"] or "").strip():
                errors.append(prefix+"missing version")
            status = row["status"]
            if status not in {"draft","review","locked"}:
                errors.append(prefix+"invalid status")
            if require_locked and status != "locked":
                errors.append(prefix+"not locked")
            if status == "locked" and not (row["confirmed_by"] or "").strip():
                errors.append(prefix+"missing confirmation")
            if not (row["speech_version"] or "").strip() or (speech_version and row["speech_version"] != speech_version):
                errors.append(prefix+"missing or mismatched speech version")
            path = Path(row["path"] or "")
            if path.is_absolute() or not row["path"]:
                errors.append(prefix+"path must be nonempty and relative to root")
                continue
            target = (root / path).resolve()
            if not target.is_relative_to(root) or ".." in path.parts:
                errors.append(prefix+"unsafe path")
                continue
            if target in seen:
                errors.append(prefix+"duplicate slide file")
            seen.add(target)
            if not target.is_file():
                errors.append(prefix+"missing file")
                continue
            sha = (row["sha256"] or "").lower()
            if not re.fullmatch(r"[0-9a-f]{64}",sha) or digest(target) != sha:
                errors.append(prefix+"SHA-256 missing or mismatched")
    if not rows:
        errors.append("Manifest has no slides")
    if rows != list(range(1, len(rows)+1)):
        errors.append("Pages must be in ascending contiguous order, without duplicates")
    return {"passed":not errors,"slide_count":len(rows),"errors":errors,
            "note":"Structural check only; factual, visual and timing QA still required"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--speech-version")
    p.add_argument("--require-locked",action="store_true")
    a=p.parse_args()
    try:
        result=check(a.manifest,a.root,a.speech_version,a.require_locked)
    except (OSError,ValueError,TypeError) as e:
        result={"passed":False,"errors":[str(e)]}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result["passed"] else 1
if __name__=="__main__":
    sys.exit(main())
