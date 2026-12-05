import re
import shlex
from dataclasses import dataclass, field


DISABLED_PREFIX = "#SSHMDisabled "


@dataclass
class HostBlock:
    start: int
    end: int
    header: str
    patterns: list[str] = field(default_factory=list)
    options: dict[str, list[str]] = field(default_factory=dict)
    raw_options: dict[str, list[str]] = field(default_factory=dict)
    disabled: bool = False

    @property
    def is_simple_alias(self) -> bool:
        return len(self.patterns) == 1 and bool(
            re.fullmatch(r"[A-Za-z0-9._-]+", self.patterns[0])
        )


def tokenize(line: str) -> list[str]:
    """Split a directive, accepting Keyword=value and quoted arguments.

    Fail closed on malformed quotes and unsupported continuations.
    """
    if line.rstrip().endswith("\\"):
        raise ValueError("SSH continuation lines are not supported yet.")
    line = re.sub(r"^(\s*[^\s=#]+)\s*=\s*", r"\1 ", line, count=1)
    return shlex.split(line, comments=True, posix=True)


def parse_config(content: str) -> list[HostBlock]:
    lines = content.splitlines(keepends=True)
    blocks = []
    current = None
    for index, line in enumerate(lines):
        disabled = line.startswith(DISABLED_PREFIX)
        if disabled:
            line = line[len(DISABLED_PREFIX):]
        tokens = tokenize(line)
        if not tokens:
            continue
        keyword, values = tokens[0].lower(), tokens[1:]
        if not values:
            raise ValueError(f"Missing value at SSH config line {index + 1}.")
        if keyword in {"host", "match"}:
            if current is not None:
                current.end = index
            current = None
            if keyword == "host":
                current = HostBlock(index, len(lines), line, values, disabled=disabled)
                blocks.append(current)
        elif current is not None:
            current.options.setdefault(keyword, []).append(" ".join(values))
            # Retain quoting for record export/import of unknown directives.
            raw_value = re.sub(r'^\s*[^\s=]+\s*(?:=\s*)?', '', line, count=1).rstrip('\r\n')
            current.raw_options.setdefault(keyword, []).append(raw_value)
    return blocks
