#!/usr/bin/env python3
"""Generate Sileo/Zebra-compatible APT repository index files into _site/."""

import bz2
import gzip
import hashlib
import lzma
import os
import shutil
import subprocess
from email.utils import formatdate

REPO_BASE_URL = "https://hoangnguyennaaa.github.io/repo"

PACKAGE_META = {
    "com.hoangnguyen.duodock": {
        "Icon": f"{REPO_BASE_URL}/assets/icons/duodock.png",
        "SileoDepiction": f"{REPO_BASE_URL}/depictions/com.hoangnguyen.duodock/depiction.json",
        "Depiction": f"{REPO_BASE_URL}/depictions/com.hoangnguyen.duodock/index.html",
        "Tag": "compatible_min::ios15.0, compatible_max::ios18.6.2, role::tweaks",
    },
    "com.hoangnguyen.compactstatusbartweak": {
        "Icon": f"{REPO_BASE_URL}/assets/icons/compactstatusbar.png",
        "SileoDepiction": f"{REPO_BASE_URL}/depictions/com.hoangnguyen.compactstatusbartweak/depiction.json",
        "Depiction": f"{REPO_BASE_URL}/depictions/com.hoangnguyen.compactstatusbartweak/index.html",
        "Tag": "compatible_min::ios15.0, compatible_max::ios18.6.2, role::tweaks",
    },
    "com.hoangnguyen.duopad": {
        "Icon": f"{REPO_BASE_URL}/assets/icons/duopad.png",
        "SileoDepiction": f"{REPO_BASE_URL}/depictions/com.hoangnguyen.duopad/depiction.json",
        "Depiction": f"{REPO_BASE_URL}/depictions/com.hoangnguyen.duopad/index.html",
        "Tag": "compatible_min::ios16.0, compatible_max::ios18.6.2, role::tweaks",
    },
}


def enrich_stanza(stanza: str) -> str:
    lines = [line for line in stanza.strip("\n").split("\n") if line.strip() != ""]
    pkg_id = None
    existing_keys = set()
    for line in lines:
        if ":" in line and not line.startswith(" "):
            k = line.split(":", 1)[0].strip()
            existing_keys.add(k)
            if k == "Package":
                pkg_id = line.split(":", 1)[1].strip()

    meta = PACKAGE_META.get(pkg_id, {})
    for key, value in meta.items():
        if key not in existing_keys:
            lines.append(f"{key}: {value}")
        elif key == "Tag":
            # Replace Tag with rich compatibility tags
            lines = [
                f"{key}: {value}" if l.startswith("Tag:") else l
                for l in lines
            ]
    return "\n".join(lines)


def hash_bytes(data: bytes) -> dict:
    return {
        "md5": hashlib.md5(data).hexdigest(),
        "sha1": hashlib.sha1(data).hexdigest(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "sha512": hashlib.sha512(data).hexdigest(),
        "size": len(data),
    }


def main():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    site = os.path.join(root, "_site")
    if os.path.exists(site):
        shutil.rmtree(site)
    os.makedirs(site, exist_ok=True)

    # Copy static repo directories & files into _site
    for folder in ["debs", "assets", "depictions"]:
        src = os.path.join(root, folder)
        if os.path.exists(src):
            shutil.copytree(src, os.path.join(site, folder))

    for fname in ["index.html", "CydiaIcon.png", "README.md"]:
        src = os.path.join(root, fname)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(site, fname))
    shutil.copy2(os.path.join(site, "CydiaIcon.png"), os.path.join(site, "RepoIcon.png"))

    # Disable Jekyll processing on GitHub Pages
    with open(os.path.join(site, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")

    # Generate Packages via dpkg-scanpackages inside _site
    raw_packages = subprocess.check_output(
        ["dpkg-scanpackages", "-m", "debs", "/dev/null"],
        cwd=site,
        text=True,
    )

    stanzas = [s for s in raw_packages.strip().split("\n\n") if s.strip()]
    enriched = [enrich_stanza(s) for s in stanzas]
    packages_text = "\n\n".join(enriched) + "\n"
    packages_bytes = packages_text.encode("utf-8")

    # Write Packages + compressed variants
    index_files = {}

    def write_index(name: str, data: bytes):
        path = os.path.join(site, name)
        with open(path, "wb") as f:
            f.write(data)
        index_files[name] = hash_bytes(data)

    write_index("Packages", packages_bytes)
    write_index("Packages.gz", gzip.compress(packages_bytes, mtime=0))
    write_index("Packages.bz2", bz2.compress(packages_bytes))
    write_index("Packages.xz", lzma.compress(packages_bytes))

    # Optional zstd compression if zstd CLI exists
    if shutil.which("zstd"):
        zst_data = subprocess.check_output(["zstd", "-q", "-c", "-19"], input=packages_bytes)
        write_index("Packages.zst", zst_data)

    # Build Release file
    release_lines = [
        "Origin: Hoangnguyen Repo",
        "Label: Hoangnguyen Repo",
        "Suite: stable",
        "Version: 1.0",
        "Codename: ios",
        f"Date: {formatdate(usegmt=True)}",
        "Architectures: iphoneos-arm64",
        "Components: main",
        "Description: Kho nguon Jailbreak Rootless cua Hoangnguyen (DuoPad, DuoDock & CompactStatusBar - iOS 15-18 & iPadOS 18.6.2)",
    ]

    for label, algo in [
        ("MD5Sum:", "md5"),
        ("SHA1:", "sha1"),
        ("SHA256:", "sha256"),
        ("SHA512:", "sha512"),
    ]:
        release_lines.append(label)
        for name, info in index_files.items():
            release_lines.append(f" {info[algo]} {info['size']:>10} {name}")

    release_content = "\n".join(release_lines) + "\n"
    with open(os.path.join(site, "Release"), "w", encoding="utf-8", newline="\n") as f:
        f.write(release_content)

    print(f"Generated APT repo in {site} with {len(stanzas)} packages.")


if __name__ == "__main__":
    main()
