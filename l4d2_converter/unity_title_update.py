"""Download the exact official TU used by the tested Loader patch bundle.

Unity's catalogue `hash` is NOT the SHA-1 of the downloaded file. Verification
uses our independently recorded whole-package SHA-256, size and STFS identity.
The verified downloaded package supplies all official update data at runtime.
"""
from pathlib import Path
import hashlib
import json
import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

TITLE_ID = '454108D4'
MEDIA_ID = '0E79403B'
UPDATE_ID = '22457'
BASE_VERSION = '00000003'
PACKAGE_SIZE = 5226496
PACKAGE_SHA256 = 'e55ceef968f03bc820abecc71b5a11ef9cfe9449195d8277ad7b0b9abc497198'
PACKAGE_NAME = 'TU_12K226K_000000C000000.00000000001G3'
INFO_URL = 'https://xboxunity.net/Resources/Lib/TitleUpdateInfo.php?titleid=' + TITLE_ID
DOWNLOAD_URL = 'https://xboxunity.net/Resources/Lib/TitleUpdate.php?tuid=' + UPDATE_ID


def _check_url(url):
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != 'https' or parsed.hostname not in ('xboxunity.net', 'www.xboxunity.net')
            or parsed.username or parsed.password or parsed.port not in (None, 443)):
        raise ValueError('Xbox Unity returned an unsupported download address')


class _UnityRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url):
    _check_url(url)
    request = urllib.request.Request(url, headers={'User-Agent': 'Leave2Converter-TitleUpdate/1',
                                                   'Accept-Encoding': 'identity'})
    return urllib.request.build_opener(_UnityRedirect()).open(request, timeout=30)


def _read(response, limit, deadline):
    if time.monotonic() > deadline:
        raise TimeoutError('Xbox Unity download took too long; please retry')
    return response.read(limit)


def validate_catalog(data):
    """Select only the supported revision; never automatically pick a newer TU."""
    if not isinstance(data, dict) or not isinstance(data.get('MediaIDS'), list):
        raise ValueError('Xbox Unity returned an unrecognised title-update listing')
    for media in data['MediaIDS']:
        if not isinstance(media, dict) or str(media.get('MediaID', '')).upper() != MEDIA_ID:
            continue
        updates = media.get('Updates', [])
        if not isinstance(updates, list):
            continue
        for update in updates:
            if not isinstance(update, dict) or str(update.get('TitleUpdateID')) != UPDATE_ID:
                continue
            if str(update.get('BaseVersion', '')).upper() != BASE_VERSION or str(update.get('Version')) != '6':
                raise ValueError('Xbox Unity changed the supported update metadata; download stopped')
            return update
    raise ValueError('Xbox Unity did not list the verified L4D2 update for media ' + MEDIA_ID)


def verify_package(path):
    path = Path(path)
    if path.stat().st_size != PACKAGE_SIZE:
        raise ValueError('Title-update package has the wrong size')
    sha = hashlib.sha256()
    with path.open('rb') as stream:
        header = stream.read(0x400)
        sha.update(header)
        for block in iter(lambda: stream.read(256 * 1024), b''):
            sha.update(block)
    if (header[:4] not in (b'LIVE', b'PIRS', b'CON ')
            or header[0x344:0x348] != bytes.fromhex('000B0000')
            or header[0x354:0x358].hex().upper() != MEDIA_ID
            or header[0x35c:0x360].hex().upper() != BASE_VERSION
            or header[0x360:0x364].hex().upper() != TITLE_ID):
        raise ValueError('Downloaded package is not the supported L4D2 title update')
    if sha.hexdigest() != PACKAGE_SHA256:
        raise ValueError('Title-update checksum does not match the tested official package')
    return path


def import_title_update(source, cache_dir, progress=lambda _: None):
    """Verify a user-owned package and atomically cache a verified copy; no network."""
    source = verify_package(source)
    cache = Path(cache_dir)
    destination = cache / PACKAGE_NAME
    cache.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        progress('Verifying your title-update file…')
        with source.open('rb') as stream:
            data = stream.read(PACKAGE_SIZE + 1)
        with tempfile.NamedTemporaryFile(dir=cache, prefix='.import-tu-', suffix='.part', delete=False) as out:
            temporary = Path(out.name)
            out.write(data)
        verify_package(temporary)
        os.replace(temporary, destination)
        temporary = None
        progress('Your title update was verified and saved for future patches.')
        return {'status': 'title-update-ready', 'path': str(destination), 'cached': True,
                'imported': True, 'sha256': PACKAGE_SHA256, 'update_id': UPDATE_ID}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def obtain_title_update(cache_dir, progress=lambda _: None):
    """No network on a valid cache hit. Publish only a fully verified download."""
    cache = Path(cache_dir)
    destination = cache / PACKAGE_NAME
    if destination.is_file():
        try:
            verify_package(destination)
        except (OSError, ValueError):
            progress('Saved title update failed verification; downloading a fresh copy.')
        else:
            progress('Using the verified saved Xbox Unity title update.')
            return {'status': 'title-update-ready', 'path': str(destination), 'cached': True,
                    'sha256': PACKAGE_SHA256, 'update_id': UPDATE_ID}
    deadline = time.monotonic() + 180
    temporary = None
    try:
        progress('Checking Xbox Unity for the tested L4D2 version 6 update…')
        with _open(INFO_URL) as response:
            _check_url(response.geturl())
            raw = _read(response, 1024 * 1024 + 1, deadline)
        if len(raw) > 1024 * 1024:
            raise ValueError('Xbox Unity title-update listing is unexpectedly large')
        validate_catalog(json.loads(raw.decode('utf-8-sig')))
        cache.mkdir(parents=True, exist_ok=True)
        progress('Downloading verified L4D2 title update from Xbox Unity (about 5 MiB)…')
        with _open(DOWNLOAD_URL) as response:
            _check_url(response.geturl())
            length = response.headers.get('Content-Length')
            if length is not None and int(length) != PACKAGE_SIZE:
                raise ValueError('Xbox Unity reported an unexpected title-update size')
            with tempfile.NamedTemporaryFile(dir=cache, prefix='.unity-tu-', suffix='.part', delete=False) as out:
                temporary = Path(out.name)
                total = 0
                while True:
                    block = _read(response, min(256 * 1024, PACKAGE_SIZE - total + 1), deadline)
                    if not block:
                        break
                    total += len(block)
                    if total > PACKAGE_SIZE:
                        raise ValueError('Xbox Unity download exceeds the verified package size')
                    out.write(block)
        verify_package(temporary)
        os.replace(temporary, destination)
        temporary = None
        progress('Xbox Unity title update verified: exact match to the working patch revision.')
        return {'status': 'title-update-ready', 'path': str(destination), 'cached': False,
                'sha256': PACKAGE_SHA256, 'update_id': UPDATE_ID}
    except (OSError, ValueError, urllib.error.URLError) as exc:
        raise ValueError('Could not obtain the verified Xbox Unity title update: ' + str(exc)
                         + '. No game files were changed. Retry after checking your connection. No title update is bundled.') from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
