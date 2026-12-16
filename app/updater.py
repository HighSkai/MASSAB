"""Checks GitHub for a newer MASSAB, and installs it.

The check asks GitHub's API for the latest release: a draft or pre-release
never counts. Nothing about this PC, the screen or the settings goes with it.
The API allows 60 questions an hour from one internet address, which a VPN or
a shared connection can use up, so when it says no, the check reads which
release github.com/.../releases/latest leads to instead.

Only an installed MASSAB updates itself. It downloads the release's
MASSAB-Setup-x.y.z.exe, checks it against the SHA-256 GitHub lists for it (or
the MASSAB-Setup-x.y.z.exe.sha256 published beside it), and runs it quietly;
the setup waits for MASSAB to close, replaces the program and leaves settings
and the AI alone. Run from a git clone or a ZIP, a new version is only
announced, with a link to its page.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from paths import DATA_DIR, INSTALLED
from version import REPO, VERSION

LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases"
LATEST_PAGE = f"{RELEASES_URL}/latest"      # redirects to the latest release's page
DOWNLOAD_URL = RELEASES_URL + "/download/{tag}/{name}"
SETUP_NAME = re.compile(r"^MASSAB-Setup-[0-9][\w.\-]*\.exe$", re.I)
UPDATES_DIR = os.path.join(DATA_DIR, "updates")
# The setup waits while a MASSAB holds this, so an update never copies over a running one.
INSTANCE_MUTEX = "MASSAB.App.Running"
USER_AGENT = "MASSAB-updater"
TIMEOUT = 15
CHUNK = 1 << 16
MAX_SETUP_BYTES = 1 << 30   # far more than any setup; a bigger download is something else


class UpdateError(Exception):
    """A check or download that didn't work, in words for the window."""


@dataclass(frozen=True)
class Release:
    version: tuple          # (2, 3, 0)
    tag: str                # "v2.3.0"
    page: str               # the release's page on GitHub
    notes: str = ""
    setup: str = ""         # the setup's file name, "" if the release has none
    setup_url: str = ""
    size: int = 0
    sha256: str = ""        # from GitHub's asset digest, when it lists one
    checksum_url: str = ""  # otherwise, the .sha256 file published beside the setup

    @property
    def label(self):
        return self.tag.lstrip("vV")


def parse_version(text):
    """"v2.1" -> (2, 1, 0). None if it isn't a version."""
    match = re.fullmatch(r"\s*[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?\s*", text or "")
    return tuple(int(part or 0) for part in match.groups()) if match else None


def newer(release, current=VERSION):
    mine = parse_version(current)
    return release is not None and mine is not None and release.version > mine


def from_json(data):
    """A Release from GitHub's JSON, or None for a draft, a pre-release or a tag that isn't a version."""
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name") or ""
    version = parse_version(tag)
    if version is None:
        return None
    setup = next((a for a in data.get("assets") or [] if SETUP_NAME.match(a.get("name") or "")), None) or {}
    digest = setup.get("digest") or ""
    url = setup.get("browser_download_url", "")
    return Release(version, tag, data.get("html_url") or RELEASES_URL, data.get("body") or "",
                   setup.get("name", ""), url, int(setup.get("size") or 0),
                   digest[7:].lower() if digest.lower().startswith("sha256:") else "",
                   url + ".sha256" if url else "")


def request(url, accept):
    return urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept,
                                                "X-GitHub-Api-Version": "2022-11-28"})


def latest(opener=urllib.request.urlopen):
    """The newest stable release, or None if there isn't one. Raises UpdateError."""
    try:
        return latest_from_api(opener)
    except UpdateError as refused:
        try:
            return latest_from_page(opener)
        except UpdateError:
            raise refused from None


def latest_from_page(opener=urllib.request.urlopen):
    """The latest release as github.com's own page names it: no notes, and the
    setup's address worked out from the tag. Its checksum comes from the
    .sha256 file beside it, and a release without one isn't installed."""
    try:
        with opener(request(LATEST_PAGE, "text/html"), timeout=TIMEOUT) as response:
            landed = response.geturl()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise UpdateError(f"GitHub answered {e.code}.") from None
    except (OSError, ValueError) as e:
        raise UpdateError(f"Couldn't reach GitHub ({reason(e)}).") from None
    # With no releases yet, GitHub sends you to the list of them instead.
    found = re.search(r"/releases/tag/([^/?#]+)/?$", landed or "")
    tag = urllib.parse.unquote(found[1]) if found else ""
    version = parse_version(tag)
    if version is None:
        return None
    name = f"MASSAB-Setup-{tag.lstrip('vV')}.exe"
    url = DOWNLOAD_URL.format(tag=urllib.parse.quote(tag), name=name)
    return Release(version, tag, landed, "", name, url, checksum_url=url + ".sha256")


def latest_from_api(opener=urllib.request.urlopen):
    try:
        with opener(request(LATEST_URL, "application/vnd.github+json"), timeout=TIMEOUT) as response:
            data = json.loads(response.read(2 << 20))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None     # no releases yet
        if e.code in (403, 429):
            raise UpdateError("GitHub is limiting checks right now. Try again in an hour.") from None
        raise UpdateError(f"GitHub answered {e.code}.") from None
    except (OSError, ValueError) as e:
        raise UpdateError(f"Couldn't reach GitHub ({reason(e)}).") from None
    return from_json(data)


def reason(error):
    inner = getattr(error, "reason", None)
    return str(inner or error) or type(error).__name__


def can_install(release, installed=INSTALLED):
    """Can this copy of MASSAB install release by itself?"""
    return installed and sys.platform == "win32" and release is not None and bool(release.setup_url)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def download(release, progress=None, folder=UPDATES_DIR, opener=urllib.request.urlopen):
    """Download release's setup into folder and check it. progress(done, total)
    is called as it goes. Returns the setup's path. Raises UpdateError."""
    if not release.setup_url:
        raise UpdateError("This release has no installer.")
    expected = release.sha256 or published_checksum(release, opener)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, os.path.basename(release.setup))
    if os.path.exists(path) and sha256(path) == expected:
        return path
    part, digest, done = path + ".part", hashlib.sha256(), 0
    try:
        with opener(request(release.setup_url, "application/octet-stream"), timeout=TIMEOUT) as response, \
                open(part, "wb") as out:
            total = int(response.headers.get("Content-Length") or release.size or 0)
            while block := response.read(CHUNK):
                done += len(block)
                if done > MAX_SETUP_BYTES:
                    raise UpdateError("The download was too large for an installer, so it was stopped.")
                out.write(block)
                digest.update(block)
                if progress:
                    progress(done, total)
    except UpdateError:
        remove(part)
        raise
    except (OSError, ValueError) as e:
        remove(part)
        raise UpdateError(f"The download stopped ({reason(e)}).") from None
    if release.size and done != release.size:
        remove(part)
        raise UpdateError("The download was cut short. Try again.")
    if digest.hexdigest() != expected:
        remove(part)
        raise UpdateError("The download failed its checksum check and was deleted.")
    os.replace(part, path)
    return path


def published_checksum(release, opener=urllib.request.urlopen):
    """The SHA-256 in the .sha256 file published with the setup. Nothing is
    installed without a checksum to hold it to."""
    try:
        with opener(request(release.checksum_url, "text/plain"), timeout=TIMEOUT) as response:
            text = response.read(4096).decode("ascii", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpdateError(f"Version {release.label} has no installer yet.") from None
        raise UpdateError(f"GitHub answered {e.code}.") from None
    except (OSError, ValueError) as e:
        raise UpdateError(f"Couldn't reach GitHub ({reason(e)}).") from None
    found = re.match(r"\s*([0-9a-fA-F]{64})\b", text)
    if not found:
        raise UpdateError("The release's checksum file is invalid, so nothing was downloaded.")
    return found[1].lower()


def clean(folder=UPDATES_DIR, current=VERSION):
    """Delete setups for this version or older, once they've done their job."""
    try:
        names = os.listdir(folder)
    except OSError:
        return
    mine = parse_version(current)
    for name in names:
        found = re.match(r"MASSAB-Setup-(.+?)\.exe(?:\.part)?$", name, re.I)
        version = parse_version(found[1]) if found else None
        if version is not None and mine is not None and version <= mine:
            remove(os.path.join(folder, name))


def run_setup(path, relaunch):
    """Start the setup on its own and return at once; MASSAB then closes. Restarting
    shows the setup's progress, and relaunches MASSAB when it's done. On close it
    installs out of sight."""
    args = [path, "/SILENT" if relaunch else "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/NOCANCEL",
            f"/RELAUNCH={1 if relaunch else 0}"]
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    subprocess.Popen(args, creationflags=flags, close_fds=True)


def hold_instance_mutex():
    """Tell a setup that MASSAB is open, for as long as it is. Returns the handle to keep."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        return ctypes.windll.kernel32.CreateMutexW(None, False, INSTANCE_MUTEX)
    except (AttributeError, OSError):
        return None
