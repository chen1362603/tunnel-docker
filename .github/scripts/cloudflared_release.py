#!/usr/bin/env python3
"""Resolve, download, and verify official cloudflared Linux release binaries."""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterable

UPSTREAM_REPO = "cloudflare/cloudflared"
API_ROOT = "https://api.github.com"
DOWNLOAD_ROOT = f"https://github.com/{UPSTREAM_REPO}/releases/download"
USER_AGENT = "cloudflared-multiarch-image-builder"

# Keep this mapping in sync with the TARGETARCH/TARGETVARIANT switch in
# Dockerfile. The upstream meaning of the ARM builds is defined in
# https://github.com/cloudflare/cloudflared/blob/master/.ci/scripts/linux/build-packages.sh
#   cloudflared-linux-arm   -> GOARM=5 -> linux/arm/v5
#   cloudflared-linux-armhf -> GOARM=7 -> linux/arm/v7
ASSET_PLATFORMS = {
    "cloudflared-linux-amd64": "linux/amd64",
    "cloudflared-linux-arm64": "linux/arm64",
    "cloudflared-linux-arm": "linux/arm/v5",
    "cloudflared-linux-armhf": "linux/arm/v7",
    "cloudflared-linux-386": "linux/386",
}

LINUX_BINARY_ASSET = re.compile(r"^cloudflared-linux-[a-z0-9]+$")
TAG_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
SHA256_PATTERN = re.compile(r"^sha256:([0-9a-f]{64})$")


class ReleaseError(RuntimeError):
    """An actionable error while resolving or downloading a release."""


def _request(url: str, *, token: str | None = None, accept: str | None = None) -> urllib.request.Request:
    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if accept:
        headers["Accept"] = accept
    return urllib.request.Request(url, headers=headers)


def _api_get(path: str) -> dict[str, Any]:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    request = _request(
        API_ROOT + path,
        token=token,
        accept="application/vnd.github+json",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ReleaseError(
                "The requested cloudflared release was not found. "
                f"Check available tags at https://github.com/{UPSTREAM_REPO}/releases."
            ) from exc
        raise ReleaseError(f"GitHub API returned HTTP {exc.code} for {path}.") from exc
    except urllib.error.URLError as exc:
        raise ReleaseError(f"Could not reach the GitHub API: {exc.reason}") from exc
    if not isinstance(data, dict):
        raise ReleaseError(f"Unexpected GitHub API response for {path}.")
    return data


def validate_tag(tag: str) -> str:
    tag = tag.strip()
    if not TAG_PATTERN.fullmatch(tag):
        raise ReleaseError(
            f"Invalid release tag {tag!r}; expected a single Docker-compatible version tag."
        )
    return tag


def _sha256_from_asset(asset: dict[str, Any]) -> str:
    digest = asset.get("digest")
    match = SHA256_PATTERN.fullmatch(digest) if isinstance(digest, str) else None
    if match is None:
        raise ReleaseError(
            f"Release asset {asset.get('name')!r} has no usable sha256 digest in the GitHub API. "
            "Refusing to publish an unverified binary."
        )
    return match.group(1)


def build_manifest(release: dict[str, Any], latest_stable_tag: str) -> dict[str, Any]:
    """Turn a GitHub release payload into a verified, ordered build manifest."""
    tag = validate_tag(str(release.get("tag_name", "")))
    if release.get("draft") is True:
        raise ReleaseError(f"Release {tag} is a draft and cannot be published.")

    assets_by_name: dict[str, dict[str, Any]] = {}
    for asset in release.get("assets", []):
        if not isinstance(asset, dict):
            continue
        name = asset.get("name")
        if not isinstance(name, str) or not LINUX_BINARY_ASSET.fullmatch(name):
            continue
        if name not in ASSET_PLATFORMS:
            raise ReleaseError(
                f"Unmapped official Linux binary {name!r} in release {tag}. "
                "Add its OCI platform mapping to .github/scripts/cloudflared_release.py "
                "and to the target-architecture switch in Dockerfile, then rerun. "
                "Failing instead of publishing an incomplete multi-architecture image."
            )
        assets_by_name[name] = asset

    selected: list[dict[str, Any]] = []
    for asset_name, platform in ASSET_PLATFORMS.items():
        asset = assets_by_name.get(asset_name)
        if asset is None:
            continue
        size = asset.get("size")
        if not isinstance(size, int) or size <= 0:
            raise ReleaseError(f"Release asset {asset_name!r} has an invalid size.")
        selected.append(
            {
                "platform": platform,
                "asset": asset_name,
                "sha256": _sha256_from_asset(asset),
                "size": size,
            }
        )

    if not selected:
        raise ReleaseError(
            f"Release {tag} contains no Linux binaries matching the supported architecture map."
        )
    missing_assets = [name for name in ASSET_PLATFORMS if name not in assets_by_name]
    if missing_assets:
        raise ReleaseError(
            f"Release {tag} is missing expected official Linux binaries: "
            + ", ".join(missing_assets)
            + ". Refusing to publish a partial multi-architecture image; retry after "
            "the upstream release finishes uploading, or update the mapping if the "
            "asset names or supported architectures intentionally changed."
        )

    return {
        "version": tag,
        "is_latest": tag == latest_stable_tag,
        "release_url": f"https://github.com/{UPSTREAM_REPO}/releases/tag/{urllib.parse.quote(tag, safe='')}",
        "published_at": release.get("published_at"),
        "platforms": ",".join(item["platform"] for item in selected),
        "assets": selected,
    }


def resolve_release(version: str | None) -> dict[str, Any]:
    """Resolve the requested tag, or the latest stable release when version is empty."""
    requested = (version or "").strip()
    if requested:
        requested = validate_tag(requested)

    latest = _api_get(f"/repos/{UPSTREAM_REPO}/releases/latest")
    latest_tag = validate_tag(str(latest.get("tag_name", "")))

    if not requested:
        release = latest
    else:
        if requested == latest_tag:
            release = latest
        else:
            quoted_tag = urllib.parse.quote(requested, safe="")
            release = _api_get(f"/repos/{UPSTREAM_REPO}/releases/tags/{quoted_tag}")

    return build_manifest(release, latest_tag)


def _download_url(version: str, asset_name: str) -> str:
    quoted_tag = urllib.parse.quote(version, safe="")
    quoted_asset = urllib.parse.quote(asset_name, safe="")
    return f"{DOWNLOAD_ROOT}/{quoted_tag}/{quoted_asset}"


def download_assets(manifest: dict[str, Any], destination: Path) -> None:
    """Download each manifest asset and verify its size and SHA-256 before use."""
    version = validate_tag(str(manifest["version"]))
    assets = manifest.get("assets")
    if not isinstance(assets, list) or not assets:
        raise ReleaseError("The release manifest has no assets to download.")
    destination.mkdir(parents=True, exist_ok=True)

    for entry in assets:
        asset_name = entry.get("asset")
        if asset_name not in ASSET_PLATFORMS:
            raise ReleaseError(f"Refusing to download unexpected asset {asset_name!r}.")
        expected_sha = entry.get("sha256")
        if not isinstance(expected_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
            raise ReleaseError(f"Invalid expected SHA-256 for {asset_name!r}.")
        expected_size = entry.get("size")
        if not isinstance(expected_size, int) or expected_size <= 0:
            raise ReleaseError(f"Invalid expected size for {asset_name!r}.")

        url = _download_url(version, asset_name)
        final_path = destination / asset_name
        partial_path = destination / (asset_name + ".part")
        final_path.unlink(missing_ok=True)
        digest = hashlib.sha256()
        size = 0

        print(f"Downloading {asset_name} ({expected_size} bytes)...", flush=True)
        try:
            request = _request(url, accept="application/octet-stream")
            with urllib.request.urlopen(request, timeout=120) as response:
                with partial_path.open("wb") as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
                        digest.update(chunk)
                        size += len(chunk)
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
            partial_path.unlink(missing_ok=True)
            raise ReleaseError(f"Download of {asset_name} failed: {exc}") from exc

        actual_sha = digest.hexdigest()
        if size != expected_size or actual_sha != expected_sha:
            partial_path.unlink(missing_ok=True)
            raise ReleaseError(
                f"Verification failed for {asset_name}: expected {expected_size} bytes / "
                f"sha256:{expected_sha}, got {size} bytes / sha256:{actual_sha}."
            )

        partial_path.replace(final_path)
        print(f"Verified {asset_name}: sha256:{actual_sha}", flush=True)


def _normalize_oci_platform(platform: dict[str, Any]) -> str | None:
    """Return a canonical platform string, or None for attestation manifests."""
    os_name = platform.get("os")
    architecture = platform.get("architecture")
    variant = platform.get("variant") or ""
    if not isinstance(os_name, str) or not isinstance(architecture, str):
        return None
    if os_name == "unknown" or architecture == "unknown":
        return None
    # OCI index descriptors may omit the default variant or spell out amd64/v1.
    if os_name == "linux" and architecture == "amd64" and variant in ("", "v1"):
        return "linux/amd64"
    if os_name == "linux" and architecture == "arm64" and variant in ("", "v8"):
        return "linux/arm64"
    # containerd treats an unqualified linux/arm platform as ARMv7.
    if os_name == "linux" and architecture == "arm" and variant == "":
        variant = "v7"
    return f"{os_name}/{architecture}/{variant}" if variant else f"{os_name}/{architecture}"


def verify_image_index(manifest: dict[str, Any], index: Any) -> list[str]:
    """Ensure a published OCI index contains every architecture in the manifest."""
    if not isinstance(index, dict) or not isinstance(index.get("manifests"), list):
        raise ReleaseError(
            "The registry returned an image manifest, not a multi-platform image index."
        )

    observed: set[str] = set()
    for descriptor in index["manifests"]:
        if not isinstance(descriptor, dict):
            continue
        platform = descriptor.get("platform")
        if not isinstance(platform, dict):
            continue
        normalized = _normalize_oci_platform(platform)
        if normalized:
            observed.add(normalized)

    expected = [entry["platform"] for entry in manifest.get("assets", [])]
    missing = [platform for platform in expected if platform not in observed]
    if missing:
        raise ReleaseError(
            "The image index is missing required platforms: "
            + ", ".join(missing)
            + ". Observed platforms: "
            + (", ".join(sorted(observed)) or "none")
            + "."
        )
    return expected


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _append_github_output(path: Path, values: Iterable[tuple[str, str]]) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as output:
        for key, value in values:
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", key):
                raise ReleaseError(f"Invalid GitHub output name {key!r}.")
            if "\n" in value or "\r" in value:
                raise ReleaseError(f"Refusing to write a multiline GitHub output for {key!r}.")
            output.write(f"{key}={value}\n")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    resolve = commands.add_parser("resolve", help="resolve a release into a build manifest")
    resolve.add_argument(
        "--version",
        default="",
        help="official cloudflared release tag; empty selects the latest stable release",
    )
    resolve.add_argument("--output", required=True, type=Path, help="build manifest output path")
    resolve.add_argument(
        "--github-output",
        type=Path,
        default=os.environ.get("GITHUB_OUTPUT"),
        help="optional GitHub Actions output file (defaults to $GITHUB_OUTPUT)",
    )

    download = commands.add_parser("download", help="download and verify manifest assets")
    download.add_argument("--metadata", required=True, type=Path, help="manifest from resolve")
    download.add_argument("--directory", required=True, type=Path, help="asset output directory")

    check = commands.add_parser(
        "check-index",
        help="verify that a raw OCI index contains every platform in a manifest",
    )
    check.add_argument("--metadata", required=True, type=Path, help="manifest from resolve")
    check.add_argument(
        "--index",
        required=True,
        type=Path,
        help="raw registry image-index JSON (for example from buildx imagetools inspect --raw)",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "resolve":
            manifest = resolve_release(args.version)
            _write_json(args.output, manifest)
            if args.github_output:
                _append_github_output(
                    args.github_output,
                    [
                        ("version", manifest["version"]),
                        ("is_latest", str(manifest["is_latest"]).lower()),
                        ("platforms", manifest["platforms"]),
                        ("asset_count", str(len(manifest["assets"]))),
                        ("release_url", manifest["release_url"]),
                    ],
                )
            print(f"Resolved cloudflared {manifest['version']} (latest stable: {manifest['is_latest']}).")
            for entry in manifest["assets"]:
                print(f"  {entry['platform']:<17} -> {entry['asset']} ({entry['sha256']})")
        elif args.command == "download":
            manifest = json.loads(args.metadata.read_text(encoding="utf-8"))
            download_assets(manifest, args.directory)
        elif args.command == "check-index":
            manifest = json.loads(args.metadata.read_text(encoding="utf-8"))
            index = json.loads(args.index.read_text(encoding="utf-8"))
            expected = verify_image_index(manifest, index)
            print(f"Image index contains all required platforms: {', '.join(expected)}")
        else:  # pragma: no cover - argparse enforces the command choices
            raise ReleaseError(f"Unknown command {args.command!r}.")
    except ReleaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"error: invalid build metadata: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
