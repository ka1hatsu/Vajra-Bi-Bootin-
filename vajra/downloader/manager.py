import hashlib
import hmac
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from vajra.sources.security import open_download_url


class DownloadError(RuntimeError):
    pass


class DownloadCancelled(DownloadError):
    pass


@dataclass(frozen=True)
class DownloadResult:
    path: str
    bytes_written: int
    sha256: str


def sha256_file(path, chunk_size=1024 * 1024, cancelled=None):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while True:
            if cancelled and cancelled():
                raise DownloadCancelled("Verification cancelled.")
            chunk = stream.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _normalise_expected_sha256(value):
    if not value:
        return None
    digest = value.strip().lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise DownloadError("Expected SHA-256 metadata is malformed.")
    return digest


def _response_size(response, offset):
    length = response.headers.get("Content-Length")
    try:
        size = int(length) if length is not None else None
    except (TypeError, ValueError) as exc:
        raise DownloadError("Invalid Content-Length header.") from exc
    if size is not None and size <= 0:
        raise DownloadError("The server returned no image data.")
    if response.status == 200:
        return size
    if response.status != 206:
        raise DownloadError(f"Unexpected HTTP status {response.status}.")
    header = response.headers.get("Content-Range", "")
    match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", header, re.IGNORECASE)
    if not match:
        raise DownloadError("Invalid Content-Range header.")
    start, end, total = map(int, match.groups())
    if start != offset or not start <= end < total:
        raise DownloadError("The server returned the wrong byte range.")
    if size is not None and size != end - start + 1:
        raise DownloadError("The server returned conflicting download lengths.")
    return total


def download_file(url, destination, expected_sha256=None, progress=None, cancelled=None, chunk_size=1024 * 1024, timeout=30):
    expected_sha256 = _normalise_expected_sha256(expected_sha256)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = Path(str(destination) + ".part")
    existing = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "Vajra-Bi/8.0"}
    # Appending to an old partial without a trusted digest can combine
    # two different releases into one apparently successful download.
    if existing and expected_sha256:
        headers["Range"] = f"bytes={existing}-"

    try:
        request = urllib.request.Request(url, headers=headers)
        try:
            response = open_download_url(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            if exc.code != 416 or "Range" not in headers:
                raise
            exc.close()
            # A cancelled verification can leave a complete .part file.
            digest = sha256_file(part, cancelled=cancelled)
            if hmac.compare_digest(digest, expected_sha256):
                os.replace(part, destination)
                return DownloadResult(str(destination), existing, digest)
            request.remove_header("Range")
            response = open_download_url(request, timeout=timeout)
    except DownloadCancelled:
        raise
    except Exception as exc:
        raise DownloadError(str(exc)) from exc

    try:
        if response.status != 206 or not request.has_header("Range"):
            existing = 0
        total = _response_size(response, existing)
        written = existing
        started = time.monotonic()
        if cancelled and cancelled():
            raise DownloadCancelled("Download cancelled.")
        with open(part, "ab" if existing else "wb") as stream:
            while True:
                if cancelled and cancelled():
                    raise DownloadCancelled("Download cancelled.")
                chunk = response.read(chunk_size)
                if not chunk:
                    break
                if total is not None and written + len(chunk) > total:
                    raise DownloadError("Download exceeded the advertised size.")
                stream.write(chunk)
                written += len(chunk)
                elapsed = max(time.monotonic() - started, 0.001)
                speed = max(written - existing, 0) / elapsed
                eta = (total - written) / speed if total and speed > 0 else None
                if progress:
                    progress(written, total, speed, eta)
    finally:
        response.close()

    if not written or (total is not None and written != total):
        raise DownloadError(f"Incomplete image. Received {written} of {total or 'unknown'} bytes.")
    digest = sha256_file(part, cancelled=cancelled)
    if cancelled and cancelled():
        raise DownloadCancelled("Verification cancelled.")
    if expected_sha256 and not hmac.compare_digest(digest.lower(), expected_sha256):
        raise DownloadError(
            f"SHA-256 mismatch. Expected {expected_sha256}, got {digest}."
        )

    os.replace(part, destination)
    return DownloadResult(str(destination), written, digest)
