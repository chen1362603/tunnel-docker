from __future__ import annotations

import contextlib
import hashlib
import io
import json
import shutil
import sys
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))

import cloudflared_release as release  # noqa: E402


@contextlib.contextmanager
def scratch_directory():
    """Create a writable scratch directory without tempfile.mkdtemp's restrictive mode."""
    base = ROOT / "tests" / "_scratch"
    base.mkdir(exist_ok=True)
    path = base / f"case-{uuid.uuid4().hex}"
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path)
        with contextlib.suppress(OSError):
            base.rmdir()


def asset(name: str, size: int = 10, digest: str | None = None) -> dict:
    return {
        "name": name,
        "size": size,
        "digest": digest or ("sha256:" + hashlib.sha256(name.encode()).hexdigest()),
    }


def make_release(tag: str = "2026.12.2", *, extra_assets: list[dict] | None = None) -> dict:
    assets = [
        asset("cloudflared-linux-amd64"),
        asset("cloudflared-linux-arm64"),
        asset("cloudflared-linux-arm"),
        asset("cloudflared-linux-armhf"),
        asset("cloudflared-linux-386"),
        asset("cloudflared-linux-amd64.deb", 12),
        asset("cloudflared-linux-arm64.rpm", 14),
        asset("cloudflared-fips-linux-amd64", 16),
        asset("cloudflared-windows-amd64.exe", 18),
    ]
    assets.extend(extra_assets or [])
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "published_at": "2026-12-17T17:26:42Z",
        "assets": assets,
    }


class BuildManifestTests(unittest.TestCase):
    def test_selects_only_raw_linux_binaries_and_maps_arm_variants(self) -> None:
        manifest = release.build_manifest(make_release(), "2026.12.2")

        self.assertEqual(manifest["version"], "2026.12.2")
        self.assertTrue(manifest["is_latest"])
        self.assertEqual(
            manifest["platforms"],
            "linux/amd64,linux/arm64,linux/arm/v5,linux/arm/v7,linux/386",
        )
        self.assertEqual(
            [(item["platform"], item["asset"]) for item in manifest["assets"]],
            [
                ("linux/amd64", "cloudflared-linux-amd64"),
                ("linux/arm64", "cloudflared-linux-arm64"),
                ("linux/arm/v5", "cloudflared-linux-arm"),
                ("linux/arm/v7", "cloudflared-linux-armhf"),
                ("linux/386", "cloudflared-linux-386"),
            ],
        )
        for item in manifest["assets"]:
            self.assertEqual(
                item["sha256"],
                hashlib.sha256(item["asset"].encode()).hexdigest(),
            )

    def test_older_release_does_not_update_latest(self) -> None:
        manifest = release.build_manifest(make_release("2026.11.2"), "2026.12.2")
        self.assertFalse(manifest["is_latest"])

    def test_prerelease_does_not_update_latest(self) -> None:
        payload = make_release("2026.13.0-rc.1")
        payload["prerelease"] = True
        manifest = release.build_manifest(payload, "2026.12.2")
        self.assertFalse(manifest["is_latest"])

    def test_unknown_linux_binary_fails_instead_of_publishing_partial_image(self) -> None:
        payload = make_release(extra_assets=[asset("cloudflared-linux-riscv64")])
        with self.assertRaisesRegex(release.ReleaseError, "cloudflared-linux-riscv64"):
            release.build_manifest(payload, "2026.12.2")

    def test_missing_digest_is_rejected(self) -> None:
        payload = make_release()
        payload["assets"][0]["digest"] = None
        with self.assertRaisesRegex(release.ReleaseError, "no usable sha256 digest"):
            release.build_manifest(payload, "2026.12.2")

    def test_draft_is_rejected(self) -> None:
        payload = make_release()
        payload["draft"] = True
        with self.assertRaisesRegex(release.ReleaseError, "draft"):
            release.build_manifest(payload, "2026.12.2")

    def test_no_linux_binaries_is_rejected(self) -> None:
        payload = make_release()
        payload["assets"] = [asset("cloudflared-windows-amd64.exe")]
        with self.assertRaisesRegex(release.ReleaseError, "no Linux binaries"):
            release.build_manifest(payload, "2026.12.2")

    def test_partially_uploaded_release_is_rejected(self) -> None:
        payload = make_release()
        payload["assets"] = [a for a in payload["assets"] if a["name"] != "cloudflared-linux-386"]
        with self.assertRaisesRegex(release.ReleaseError, "missing expected.*cloudflared-linux-386"):
            release.build_manifest(payload, "2026.12.2")


class ResolveReleaseTests(unittest.TestCase):
    def test_empty_version_uses_latest_stable_and_marks_it_latest(self) -> None:
        latest = make_release()
        with patch.object(release, "_api_get", return_value=latest) as api_get:
            manifest = release.resolve_release("")
        api_get.assert_called_once_with("/repos/cloudflare/cloudflared/releases/latest")
        self.assertEqual(manifest["version"], "2026.12.2")
        self.assertTrue(manifest["is_latest"])

    def test_explicit_version_is_fetched_by_tag(self) -> None:
        latest = make_release()
        older = make_release("2026.11.2")

        def fake_api(path: str) -> dict:
            if path.endswith("/releases/latest"):
                return latest
            if path.endswith("/releases/tags/2026.11.2"):
                return older
            raise AssertionError(path)

        with patch.object(release, "_api_get", side_effect=fake_api):
            manifest = release.resolve_release("2026.11.2")
        self.assertEqual(manifest["version"], "2026.11.2")
        self.assertFalse(manifest["is_latest"])

    def test_explicit_latest_tag_uses_latest_payload(self) -> None:
        latest = make_release()

        def fake_api(path: str) -> dict:
            self.assertTrue(path.endswith("/releases/latest"))
            return latest

        with patch.object(release, "_api_get", side_effect=fake_api):
            manifest = release.resolve_release("2026.12.2")
        self.assertTrue(manifest["is_latest"])

    def test_invalid_tag_is_rejected_before_api_access(self) -> None:
        with patch.object(release, "_api_get") as api_get:
            with self.assertRaisesRegex(release.ReleaseError, "Invalid release tag"):
                release.resolve_release("2026.12.2; echo injected")
        api_get.assert_not_called()

    def test_missing_release_returns_actionable_error(self) -> None:
        error = urllib.error.HTTPError(
            "https://api.github.com/example", 404, "Not Found", {}, io.BytesIO()
        )
        with patch.object(release.urllib.request, "urlopen", side_effect=error):
            with self.assertRaisesRegex(release.ReleaseError, "releases"):
                release.resolve_release("2999.1.1")

    def test_github_output_file_only_contains_safe_keys(self) -> None:
        latest = make_release()
        with scratch_directory() as root:
            github_output = root / "github-output.txt"
            with patch.object(release, "_api_get", return_value=latest):
                manifest = release.resolve_release("")
            release._append_github_output(
                github_output,
                [
                    ("version", manifest["version"]),
                    ("is_latest", str(manifest["is_latest"]).lower()),
                    ("platforms", manifest["platforms"]),
                ],
            )
            self.assertEqual(
                github_output.read_text(encoding="utf-8"),
                "version=2026.12.2\n"
                "is_latest=true\n"
                "platforms=linux/amd64,linux/arm64,linux/arm/v5,linux/arm/v7,linux/386\n",
            )
            with self.assertRaisesRegex(release.ReleaseError, "multiline"):
                release._append_github_output(github_output, [("version", "bad\nvalue")])


class FakeResponse(io.BytesIO):
    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


class DownloadTests(unittest.TestCase):
    def manifest(self, payload: bytes) -> dict:
        return {
            "version": "2026.12.2",
            "assets": [
                {
                    "asset": "cloudflared-linux-amd64",
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "size": len(payload),
                }
            ],
        }

    def test_download_verifies_and_renames_atomically(self) -> None:
        payload = b"official release bytes"
        with scratch_directory() as destination, patch.object(
            release.urllib.request, "urlopen", return_value=FakeResponse(payload)
        ) as urlopen:
            release.download_assets(self.manifest(payload), destination)
            self.assertEqual((destination / "cloudflared-linux-amd64").read_bytes(), payload)
            self.assertFalse((destination / "cloudflared-linux-amd64.part").exists())
            request = urlopen.call_args.args[0]
            self.assertEqual(
                request.full_url,
                "https://github.com/cloudflare/cloudflared/releases/download/2026.12.2/cloudflared-linux-amd64",
            )

    def test_checksum_mismatch_removes_partial_file(self) -> None:
        payload = b"tampered release bytes"
        manifest = self.manifest(payload)
        manifest["assets"][0]["sha256"] = "0" * 64
        with scratch_directory() as destination, patch.object(
            release.urllib.request, "urlopen", return_value=FakeResponse(payload)
        ):
            (destination / "cloudflared-linux-amd64").write_bytes(b"stale binary")
            with self.assertRaisesRegex(release.ReleaseError, "Verification failed"):
                release.download_assets(manifest, destination)
            self.assertFalse((destination / "cloudflared-linux-amd64").exists())
            self.assertFalse((destination / "cloudflared-linux-amd64.part").exists())

    def test_size_mismatch_is_rejected(self) -> None:
        payload = b"short"
        manifest = self.manifest(payload)
        manifest["assets"][0]["size"] += 1
        with scratch_directory() as destination, patch.object(
            release.urllib.request, "urlopen", return_value=FakeResponse(payload)
        ):
            with self.assertRaisesRegex(release.ReleaseError, "Verification failed"):
                release.download_assets(manifest, destination)

    def test_unexpected_asset_name_is_rejected_before_network(self) -> None:
        manifest = {"version": "2026.12.2", "assets": [{"asset": "../escape"}]}
        with scratch_directory() as destination, patch.object(
            release.urllib.request, "urlopen"
        ) as urlopen:
            with self.assertRaisesRegex(release.ReleaseError, "unexpected asset"):
                release.download_assets(manifest, destination)
            urlopen.assert_not_called()

    def test_invalid_metadata_does_not_create_download(self) -> None:
        manifest = {"version": "2026.12.2", "assets": []}
        with scratch_directory() as destination:
            with self.assertRaisesRegex(release.ReleaseError, "no assets"):
                release.download_assets(manifest, destination)


class ImageIndexTests(unittest.TestCase):
    def manifest(self) -> dict:
        return release.build_manifest(make_release(), "2026.12.2")

    def test_accepts_normalized_platforms_and_attestations(self) -> None:
        index = {
            "mediaType": "application/vnd.oci.image.index.v1+json",
            "manifests": [
                {"platform": {"os": "linux", "architecture": "amd64", "variant": "v1"}},
                {"platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}},
                {"platform": {"os": "linux", "architecture": "arm", "variant": "v5"}},
                {"platform": {"os": "linux", "architecture": "arm", "variant": "v7"}},
                {"platform": {"os": "linux", "architecture": "386"}},
                {
                    "platform": {"os": "unknown", "architecture": "unknown"},
                    "annotations": {"vnd.docker.reference.type": "attestation-manifest"},
                },
            ],
        }
        self.assertEqual(
            release.verify_image_index(self.manifest(), index),
            ["linux/amd64", "linux/arm64", "linux/arm/v5", "linux/arm/v7", "linux/386"],
        )

    def test_missing_architecture_is_reported(self) -> None:
        index = {
            "manifests": [
                {"platform": {"os": "linux", "architecture": "amd64"}},
                {"platform": {"os": "linux", "architecture": "arm64"}},
                {"platform": {"os": "linux", "architecture": "arm", "variant": "v7"}},
                {"platform": {"os": "linux", "architecture": "386"}},
            ]
        }
        with self.assertRaisesRegex(release.ReleaseError, "linux/arm/v5"):
            release.verify_image_index(self.manifest(), index)

    def test_single_platform_manifest_is_rejected(self) -> None:
        with self.assertRaisesRegex(release.ReleaseError, "not a multi-platform image index"):
            release.verify_image_index(self.manifest(), {"schemaVersion": 2, "config": {}})

    def test_unqualified_arm_is_treated_as_armv7(self) -> None:
        index = {
            "manifests": [
                {"platform": {"os": "linux", "architecture": "amd64"}},
                {"platform": {"os": "linux", "architecture": "arm64"}},
                {"platform": {"os": "linux", "architecture": "arm", "variant": "v5"}},
                {"platform": {"os": "linux", "architecture": "arm"}},
                {"platform": {"os": "linux", "architecture": "386"}},
            ]
        }
        release.verify_image_index(self.manifest(), index)


class DistributionComplianceTests(unittest.TestCase):
    def test_license_notices_exist_and_are_copied_into_image(self) -> None:
        required_text = {
            "LICENSE": "Apache License",
            "third_party/cloudflared/LICENSE": "Apache License",
            "third_party/alpine-ca-certificates/MPL-2.0.txt": "Mozilla Public License Version 2.0",
            "third_party/alpine-ca-certificates/MIT.txt": "MIT License",
            "THIRD_PARTY_NOTICES.md": "cloudflared",
        }
        for relative_path, marker in required_text.items():
            path = ROOT / relative_path
            self.assertTrue(path.is_file(), f"missing required legal file: {relative_path}")
            self.assertIn(marker, path.read_text(encoding="utf-8"))

        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn(
            "COPY LICENSE THIRD_PARTY_NOTICES.md /usr/share/doc/tunnel-docker/",
            dockerfile,
        )
        self.assertIn(
            "COPY third_party/ /usr/share/licenses/third-party/",
            dockerfile,
        )

        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        for installed_path in [
            "/usr/share/doc/tunnel-docker/LICENSE",
            "/usr/share/doc/tunnel-docker/THIRD_PARTY_NOTICES.md",
            "/usr/share/licenses/third-party/cloudflared/LICENSE",
            "/usr/share/licenses/third-party/alpine-ca-certificates/MPL-2.0.txt",
            "/usr/share/licenses/third-party/alpine-ca-certificates/MIT.txt",
        ]:
            self.assertIn(installed_path, notices)
            if "/third-party/" in installed_path:
                repo_relative = "third_party/" + installed_path.split("/third-party/", 1)[1]
                self.assertTrue((ROOT / repo_relative).is_file(), repo_relative)

    def test_root_license_matches_vendored_upstream_license(self) -> None:
        self.assertEqual(
            (ROOT / "LICENSE").read_bytes(),
            (ROOT / "third_party" / "cloudflared" / "LICENSE").read_bytes(),
        )


class WorkflowReleaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workflow = (ROOT / ".github" / "workflows" / "build-cloudflared.yml").read_text(
            encoding="utf-8"
        )

    def test_stable_build_can_create_a_v_prefixed_release_on_current_commit(self) -> None:
        for expected in [
            "contents: write",
            "gh release view",
            'git_tag="v${RELEASE_VERSION}"',
            "gh release create",
            '--target "${GITHUB_SHA}"',
            "--notes-file",
            "--latest",
            "steps.release.outputs.is_latest == 'true'",
        ]:
            self.assertIn(expected, self.workflow)

    def test_release_creation_is_idempotent_and_retried_when_missing(self) -> None:
        self.assertIn("id: github_release", self.workflow)
        self.assertIn("steps.github_release.outputs.exists == 'false'", self.workflow)
        self.assertIn(
            "(steps.release.outputs.is_latest == 'true' && steps.github_release.outputs.exists == 'false')",
            self.workflow,
        )


if __name__ == "__main__":
    unittest.main()
