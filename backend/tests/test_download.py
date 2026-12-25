"""The first start downloads every package in uv.lock. A new library must not quietly make that large again."""

import tomllib

from app.config import ROOT

LOCK = tomllib.loads((ROOT / "backend" / "uv.lock").read_text())
MOST = 100_000_000  # bytes. It was 266 MB up to v1.8, and 90 MB in v1.9


def needed() -> dict[str, dict]:
    """What the app itself needs, without the tools for testing it."""
    packages = {p["name"]: p for p in LOCK["package"]}
    out, left = {}, ["monarch-market-intelligence"]
    while left:
        name = left.pop()
        if name in out:
            continue
        out[name] = p = packages[name]
        wanted = list(p.get("dependencies", []))
        for extra in {e for q in out.values() for d in q.get("dependencies", []) for e in d.get("extra", [])}:
            wanted += p.get("optional-dependencies", {}).get(extra, [])
        left += [d["name"] for d in wanted]
    return out


def on_a_mac(package: dict) -> int:
    files = package.get("wheels", [])
    fits = [
        w["size"]
        for w in files
        if w["url"].endswith("-any.whl")
        or ("macosx" in w["url"] and ("arm64" in w["url"] or "universal2" in w["url"]) and "cp312-cp312" in w["url"])
        or ("macosx" in w["url"] and "arm64" in w["url"] and "abi3" in w["url"])
    ]
    return max(fits, default=0)


def test_the_first_download_stays_small():
    sizes = {name: on_a_mac(p) for name, p in needed().items()}
    assert sizes["pandas"] > 5_000_000 and sizes["pyarrow"] > 10_000_000  # the files were really found
    assert sum(sizes.values()) < MOST, sorted(sizes.items(), key=lambda s: -s[1])[:5]
