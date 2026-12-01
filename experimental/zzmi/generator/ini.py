import re
from pathlib import Path

from .errors import SetupError

DRAW = re.compile(r"^\s*draw\s*=", re.I)

HASH = re.compile(r"^\s*hash\s*=", re.I)

DRAWS = re.compile(r"^\s*(checktextureoverride|draw\w*)\s*=", re.I)

RUN = re.compile(r"^\s*run\s*=\s*(\S+)", re.I)

SKIN_BRANCH = re.compile(r"^\s*(el)?if\s+draw_type\s*==\s*1\s*$", re.I)

DRAW_BRANCH = re.compile(r"^\s*(el)?if\s+draw_type\s*==\s*2\b", re.I)

BRANCH_END = re.compile(r"^\s*(elif\b|else\b|endif\b)", re.I)

VB = re.compile(r"^\s*vb(\d)\s*=\s*(?:ref\s+|copy\s+)?(\S+)", re.I)

IB = re.compile(r"^\s*ib\s*=\s*(?:ref\s+|copy\s+)?(\S+)", re.I)

SK_DELTAS = re.compile(r"^\s*resource\\zzmi\\skdeltas\s*=\s*ref\s+(\S+)", re.I)

KEYVAL = re.compile(r"^\s*([^;=\s][^=]*?)\s*=\s*(.*?)\s*$")


class Ini:
	"""Line-preserving view of a 3dmigoto ini: edits keep everything else as is."""

	def __init__(self, path):
		self.path = path
		self._cache = {}
		with open(path, newline="") as f:
			self.lines = f.read().splitlines(keepends=True)
		self.eol = "\r\n" if any(line.endswith("\r\n") for line in self.lines) else "\n"
		self.indent = (
			"\t" if any(line.startswith("\t") for line in self.lines) else "    "
		)

	@property
	def lines(self):
		return self._lines

	@lines.setter
	def lines(self, lines):
		self._lines = lines
		self._cache.clear()

	def sections(self):
		"""[(name, first line, end line)] with end exclusive, cached until the lines change."""
		if "sections" not in self._cache:
			self._cache["sections"] = self._find_sections()
		return self._cache["sections"]

	def _find_sections(self):
		heads = [
			(n, line.strip()[1:-1])
			for n, line in enumerate(self.lines)
			if line.strip().startswith("[") and line.strip().endswith("]")
		]
		return [
			(name, n, heads[k + 1][0] if k + 1 < len(heads) else len(self.lines))
			for k, (n, name) in enumerate(heads)
		]

	def section(self, name):
		if "by_name" not in self._cache:
			by_name = {}
			for s in self.sections():
				by_name.setdefault(s[0].lower(), s)
			self._cache["by_name"] = by_name
		return self._cache["by_name"].get(name.lower())

	def get(self, sec, key):
		for line in self.lines[sec[1] + 1 : sec[2]]:
			m = KEYVAL.match(
				line.split(";")[0] if not line.lstrip().startswith(";") else ""
			)
			if m and m.group(1).lower() == key.lower():
				return m.group(2)
		return None

	def body_end(self, sec):
		"""Index after the section's last line of content:
		trailing blank and comment lines usually head the next block
		(XXMI's "; Resources ---")."""
		end = sec[2]
		while end > sec[1] + 1 and (
			not self.lines[end - 1].strip()
			or self.lines[end - 1].lstrip().startswith(";")
		):
			end -= 1
		return end

	def insert(self, at, texts):
		if at and not self.lines[at - 1].endswith(("\r", "\n")):
			self.lines[at - 1] += self.eol
		self.lines[at:at] = [t + self.eol for t in texts]
		self._cache.clear()


def indent_of(line):
	return line[: len(line) - len(line.lstrip())]


def resource_file(ini, name):
	sec = ini.section(name)
	if not sec:
		raise SetupError(f"[{name}] not found in {ini.path}")
	fn = ini.get(sec, "filename")
	stride = ini.get(sec, "stride")
	if not fn or not stride:
		raise SetupError(f"[{name}] needs filename and stride")
	return Path(ini.path).parent / fn.replace("\\", "/"), int(stride)


def overrides(ini):
	if "overrides" not in ini._cache:
		ini._cache["overrides"] = [
			s for s in ini.sections() if s[0].lower().startswith("textureoverride")
		]
	return ini._cache["overrides"]


def branch_end(ini, start, end):
	"""The elif / else / endif closing the branch opened at start."""
	depth = 0
	for n in range(start + 1, end):
		t = ini.lines[n].strip().lower()
		if t.startswith("if "):
			depth += 1
		elif t.startswith("endif"):
			if depth == 0:
				return n
			depth -= 1
		elif depth == 0 and BRANCH_END.match(t):
			return n
	return None
