"""Verify the disclosed security floors and **all** current release hashes in the lock."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_known_advisory_floors_and_complete_hash_lock():
    source = (ROOT / "requirements.in").read_text()
    lines = (ROOT / "requirements.txt").read_text().splitlines()
    heads = [i for i, line in enumerate(lines) if re.match(r"^[a-z][a-z0-9_-]*==", line)]
    sections = {}
    for idx, start in enumerate(heads):
        end = heads[idx + 1] if idx + 1 < len(heads) else len(lines)
        name, rhs = lines[start].split("==", 1)
        version = rhs.split()[0]
        digests = re.findall(r"--hash=sha256:([0-9a-f]{64})", "\n".join(lines[start:end]))
        sections[name] = (version, digests)
    assert len(sections) == len(heads)  # One unique pin per package
    for name, floor, count in (("pillow", (13, 0, 0), 83), ("pytest", (9, 0, 3), 2)):
        version, hashes = sections[name]
        assert f"{name}=={version}" in source.splitlines()
        assert tuple(map(int, version.split("."))) >= floor
        assert len(hashes) == count and len(hashes) == len(set(hashes))
    assert "42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca" in sections["pillow"][1]
    assert "cdcd1ba258178f7356d74170c9a81ba4eab6a5d55748bc402a5a2a6fe6be3510" in sections["pillow"][1]
    assert "07acdcf88ec174f907dc01af70bf52d49b014bbab03faeeade31c96b18c2e588" in sections["pytest"][1]


def test_npm_lock_is_past_the_cross_spawn_advisories_and_every_package_is_pinned_by_digest():
    """Dependabot 12.12: cross-spawn 7.0.6 у tools/js (перехідна залежність ESLint) — GHSA-ghv9-86vm-4v8m (critical),
    GHSA-m6qr-m48x-3xhh і GHSA-w3gc-668g-rf8f (high): ін'єкція команд на Windows; усі три закриті з 7.1.1.
    Замок — єдине джерело версій для `npm ci`, тож кожен пакет у ньому має адресу в реєстрі npm і sha512."""
    packages = json.loads((ROOT / "tools/js/package-lock.json").read_text(encoding="utf-8"))["packages"]
    spawn = packages["node_modules/cross-spawn"]
    assert tuple(map(int, spawn["version"].split("."))) >= (7, 1, 1), spawn["version"]
    assert spawn["resolved"] == f"https://registry.npmjs.org/cross-spawn/-/cross-spawn-{spawn['version']}.tgz"
    pinned = {name: meta for name, meta in packages.items() if name}
    assert len(pinned) >= 80
    for name, meta in pinned.items():
        assert re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", meta.get("integrity", "")), name
        assert meta.get("resolved", "").startswith("https://registry.npmjs.org/"), name
