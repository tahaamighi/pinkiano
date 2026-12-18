"""GitHub Releases update checking and verified Windows executable replacement."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit

APP_VERSION = "2.0.0"
AUTHOR_GITHUB_URL = "https://github.com/tahaamighi"
GITHUB_REPO = "tahaamighi/Pinkiano"
GITHUB_RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=100"
_SEMVER = re.compile(
    r"^[vV]?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)
_SUPPORTED_ASSETS = {"pinkiano.exe", "pinkiano-portable.exe"}


class UpdateCancelled(Exception):
    """Raised when a user cancels an update download."""


class IncompatibleReleaseError(ValueError):
    """Raised when no signed-for-platform release asset is available."""


@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    tag_name: str
    html_url: str
    asset_url: str
    asset_name: str
    notes: str
    asset_sha256: str = ""


def _semver(raw: str) -> tuple[int, int, int, tuple[str, ...] | None]:
    match = _SEMVER.fullmatch(raw.strip())
    if match is None:
        raise ValueError(f"Invalid semantic version: {raw!r}")
    prerelease = tuple(match.group(4).split(".")) if match.group(4) else None
    identifiers = list(prerelease or ())
    if match.group(5):
        identifiers.extend(match.group(5).split("."))
    for identifier in identifiers:
        if identifier.isdigit() and len(identifier) > 1 and identifier.startswith("0"):
            raise ValueError(f"Invalid semantic version: {raw!r}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), prerelease


def parse_version(raw: str) -> tuple[int, ...]:
    """Return the numeric version components for legacy callers."""
    major, minor, patch, _ = _semver(raw)
    return major, minor, patch


def _compare_versions(
    left: tuple[int, int, int, tuple[str, ...] | None],
    right: tuple[int, int, int, tuple[str, ...] | None],
) -> int:
    left_base, right_base = left[:3], right[:3]
    if left_base != right_base:
        return 1 if left_base > right_base else -1
    left_pre, right_pre = left[3], right[3]
    if left_pre == right_pre:
        return 0
    if left_pre is None:
        return 1
    if right_pre is None:
        return -1
    for left_part, right_part in zip(left_pre, right_pre):
        if left_part == right_part:
            continue
        left_numeric, right_numeric = left_part.isdigit(), right_part.isdigit()
        if left_numeric and right_numeric:
            return 1 if int(left_part) > int(right_part) else -1
        if left_numeric != right_numeric:
            return -1 if left_numeric else 1
        return 1 if left_part > right_part else -1
    return (len(left_pre) > len(right_pre)) - (len(left_pre) < len(right_pre))


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    try:
        return _compare_versions(_semver(latest), _semver(current)) > 0
    except ValueError:
        return False


def _supported_executable_name() -> str | None:
    if (
        platform.system() != "Windows"
        or sys.maxsize <= 2**32
        or platform.machine().lower() not in (
            "amd64",
            "x86_64",
        )
    ):
        return None
    name = Path(sys.executable).name.lower()
    if name in _SUPPORTED_ASSETS:
        return name
    return "pinkiano.exe"


def _asset_digest(asset: dict) -> str:
    digest = str(asset.get("digest") or "").strip()
    match = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", digest)
    return match.group(1).lower() if match else ""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _release_info(release: dict, expected_asset: str) -> ReleaseInfo | None:
    tag = str(release.get("tag_name") or "").strip()
    try:
        version_tuple = _semver(tag)
    except ValueError:
        return None
    if version_tuple[3] is not None:
        return None

    match = next(
        (
            asset
            for asset in release.get("assets", []) or []
            if str(asset.get("name") or "").casefold() == expected_asset
        ),
        None,
    )
    if match is None:
        return None
    asset_url = str(match.get("browser_download_url") or "").strip()
    parsed_url = urlsplit(asset_url)
    digest = _asset_digest(match)
    if parsed_url.scheme != "https" or not parsed_url.netloc or not digest:
        return None
    return ReleaseInfo(
        version=".".join(str(value) for value in version_tuple[:3]),
        tag_name=tag,
        html_url=str(
            release.get("html_url")
            or f"https://github.com/{GITHUB_REPO}/releases"
        ),
        asset_url=asset_url,
        asset_name=str(match.get("name") or expected_asset),
        notes=str(release.get("body") or "").strip(),
        asset_sha256=digest,
    )


def fetch_latest_release(timeout: float = 8.0) -> ReleaseInfo:
    """Fetch the newest stable release compatible with this Windows x64 package."""
    expected_asset = _supported_executable_name()
    if expected_asset is None:
        raise IncompatibleReleaseError(
            "Automatic updates are available only for Windows x64 builds."
        )
    request = urllib.request.Request(
        GITHUB_RELEASES_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Pinkiano/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            releases = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise RuntimeError(
                "GitHub API rate limit reached. Please try again later."
            ) from exc
        raise RuntimeError(f"GitHub returned HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not reach GitHub Releases: {exc}") from exc

    if not isinstance(releases, list):
        raise RuntimeError("GitHub returned an invalid releases response.")
    compatible = [
        info
        for release in releases
        if isinstance(release, dict)
        and not release.get("draft")
        and not release.get("prerelease")
        for info in [_release_info(release, expected_asset)]
        if info is not None
    ]
    if not compatible:
        raise IncompatibleReleaseError(
            f"No compatible {expected_asset} release with a SHA-256 digest was found."
        )
    return max(compatible, key=lambda info: _semver(info.version)[:3])


def download_release_asset(
    url: str,
    dest: Path,
    on_progress=None,
    cancel_event: Event | None = None,
    expected_sha256: str = "",
) -> Path:
    """Download to a staging file, verify its digest, then atomically publish it."""
    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
        raise ValueError("A valid SHA-256 digest is required for update downloads.")
    download_url = urlsplit(url)
    if download_url.scheme != "https" or not download_url.netloc:
        raise ValueError("Update downloads must use HTTPS.")
    request = urllib.request.Request(
        url, headers={"User-Agent": f"Pinkiano/{APP_VERSION}"}
    )
    staging = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(request, timeout=30.0) as response:
            final_url = urlsplit(getattr(response, "geturl", lambda: url)())
            if final_url.scheme != "https":
                raise ValueError("The update server redirected to an insecure URL.")
            total = int(response.headers.get("Content-Length") or 0)
            received = 0
            with staging.open("wb") as output:
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        raise UpdateCancelled("Update download cancelled.")
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    output.write(chunk)
                    digest.update(chunk)
                    received += len(chunk)
                    if on_progress and total > 0:
                        on_progress(min(100, int(received * 100 / total)))
        if cancel_event is not None and cancel_event.is_set():
            raise UpdateCancelled("Update download cancelled.")
        if total > 0 and received != total:
            raise OSError("The downloaded update is incomplete.")
        if digest.hexdigest().lower() != expected_sha256.lower():
            raise ValueError("The downloaded update failed SHA-256 verification.")
        staging.replace(dest)
        return dest
    except Exception:
        if staging.exists():
            staging.unlink()
        raise


def schedule_exe_replacement(
    new_exe: Path,
    version: str = APP_VERSION,
    expected_sha256: str = "",
) -> bool:
    """Replace the running packaged executable with rollback on launch failure."""
    if not getattr(sys, "frozen", False) or sys.platform != "win32":
        return False
    version = ".".join(str(value) for value in parse_version(version))
    current_exe = Path(sys.executable).resolve()
    if current_exe.name.casefold() not in _SUPPORTED_ASSETS:
        raise IncompatibleReleaseError("Unsupported Pinkiano executable format.")
    staged_exe = Path(new_exe).resolve()
    if not staged_exe.is_file():
        raise FileNotFoundError(f"Downloaded update is missing: {staged_exe}")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
        raise ValueError("A verified SHA-256 digest is required to install an update.")
    staged_digest = _sha256_file(staged_exe)
    if staged_digest.lower() != expected_sha256.lower():
        raise ValueError("The staged update failed SHA-256 verification.")

    pid = os.getpid()
    helper = Path(tempfile.gettempdir()) / f"pinkiano_update_{pid}.bat"
    backup = current_exe.with_name(current_exe.name + ".previous")
    failed = current_exe.with_name(current_exe.name + ".failed")
    status_file = current_exe.with_name(current_exe.name + ".update-status")
    script = (
        "@echo off\r\n"
        "setlocal\r\n"
        "timeout /t 2 /nobreak >nul\r\n"
        ":waitloop\r\n"
        f'tasklist /FI "PID eq {pid}" | find "{pid}" >nul\r\n'
        "if not errorlevel 1 (\r\n"
        "  timeout /t 1 /nobreak >nul\r\n"
        "  goto waitloop\r\n"
        ")\r\n"
        f'move /y "{current_exe}" "{backup}" >nul\r\n'
        "if errorlevel 1 goto abort\r\n"
        f'move /y "{staged_exe}" "{current_exe}" >nul\r\n'
        "if errorlevel 1 goto rollback\r\n"
        f'(echo success {version}) > "{status_file}"\r\n'
        f'start "" /wait "{current_exe}"\r\n'
        'if not "%errorlevel%"=="0" goto rollback\r\n'
        f'del /q "{backup}"\r\n'
        "goto finish\r\n"
        ":rollback\r\n"
        f'if exist "{current_exe}" move /y "{current_exe}" "{failed}" >nul\r\n'
        f'if exist "{backup}" move /y "{backup}" "{current_exe}" >nul\r\n'
        f'if exist "{status_file}" del /q "{status_file}"\r\n'
        f'(echo failed {version}) > "{status_file}"\r\n'
        f'if exist "{current_exe}" start "" "{current_exe}"\r\n'
        f'if exist "{failed}" del /q "{failed}"\r\n'
        "goto finish\r\n"
        ":abort\r\n"
        f'(echo failed {version}) > "{status_file}"\r\n'
        f'if exist "{current_exe}" start "" "{current_exe}"\r\n'
        ":finish\r\n"
        'del /q "%~f0"\r\n'
    )
    helper.write_text(script, encoding="utf-8")
    try:
        subprocess.Popen(
            ["cmd.exe", "/c", str(helper)],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            close_fds=True,
        )
    except OSError:
        helper.unlink(missing_ok=True)
        raise
    return True


def consume_update_status() -> tuple[str, str] | None:
    """Read and remove the update helper's one-shot success or rollback status."""
    if not getattr(sys, "frozen", False) or sys.platform != "win32":
        return None
    status_file = Path(sys.executable).resolve().with_name(
        Path(sys.executable).name + ".update-status"
    )
    try:
        status = status_file.read_text(encoding="utf-8").strip().split(maxsplit=1)
    except FileNotFoundError:
        return None
    status_file.unlink()
    if len(status) != 2 or status[0] not in ("success", "failed"):
        raise ValueError("Invalid update status marker.")
    parse_version(status[1])
    return status[0], status[1]
