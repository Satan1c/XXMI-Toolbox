import json
import shutil
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from .notes import changes_of
from .version import Version, asset_name, parse_version

REPOSITORY = "Satan1c/XXMI-Toolbox"
RELEASES_PAGE = f"https://github.com/{REPOSITORY}/releases"
_API = f"https://api.github.com/repos/{REPOSITORY}/releases"
_ACCEPT = "application/vnd.github+json"
_TIMEOUT = 15


@dataclass
class Release:
	version: Version
	tag: str
	page: str
	download_url: str | None
	changes: list[str] = field(default_factory=list)


def _ssl_context() -> ssl.SSLContext:
	# Python can miss the system certificates on macOS and some Windows setups; Blender bundles certifi.
	try:
		import certifi
	except ImportError:
		return ssl.create_default_context()
	return ssl.create_default_context(cafile=certifi.where())


def _open(url: str, accept: str):
	request = urllib.request.Request(
		url, headers={"Accept": accept, "User-Agent": "xxmi-toolbox-updater"}
	)
	return urllib.request.urlopen(request, timeout=_TIMEOUT, context=_ssl_context())


def _release(data: dict, preview: bool = False) -> Release | None:
	if data.get("draft") or bool(data.get("prerelease")) != preview:
		return None
	version = parse_version(data.get("tag_name", ""))
	if version is None or len(version) != (4 if preview else 3):
		return None
	if preview and version[3] == 0:
		return None
	name = asset_name(version)
	url = next(
		(
			a["browser_download_url"]
			for a in data.get("assets", [])
			if a["name"] == name
		),
		None,
	)
	return Release(
		version,
		data["tag_name"],
		data.get("html_url", RELEASES_PAGE),
		url,
		[] if preview else changes_of(data.get("body") or ""),
	)


def _stable_release() -> Release | None:
	try:
		with _open(f"{_API}/latest", _ACCEPT) as response:
			return _release(json.load(response))
	except urllib.error.HTTPError as e:
		if e.code == 404:
			return None
		raise


def latest_releases(
	include_previews: bool = False,
) -> tuple[Release | None, Release | None]:
	"""Return the install candidate and the latest stable release for notes."""
	stable = _stable_release()
	if not include_previews:
		return stable, stable

	best = stable

	page = 1
	while True:
		with _open(f"{_API}?per_page=100&page={page}", _ACCEPT) as response:
			for data in json.load(response):
				release = _release(data, preview=True)
				if (
					release
					and release.download_url
					and (best is None or release.version > best.version)
				):
					best = release
			if 'rel="next"' not in response.headers.get("Link", ""):
				return best, stable
		page += 1


def download(url: str, path: str) -> None:
	with _open(url, "application/octet-stream") as response, open(path, "wb") as file:
		shutil.copyfileobj(response, file)
