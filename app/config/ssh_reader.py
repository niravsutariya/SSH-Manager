import hashlib
from pathlib import Path

from app.config.ssh_parser import parse_config
from app.config.group_comments import parse_groups
from app.models.connection import SSHConnection
from app.config.tags import TAGS_MARKER, parse_tags

MANAGED_OPTIONS = {"hostname", "user", "port", "identityfile"}


def first_value(options: dict[str, list[str]], key: str, default: str = "") -> str:
    return options.get(key, [default])[0]


def read_connections(config_path: Path) -> list[SSHConnection]:
    """Read explicit local fields, not effective Include/Match/default values."""
    return read_connections_snapshot(config_path)[0]


def read_connections_snapshot(config_path: Path):
    try:
        content = config_path.read_bytes()
    except FileNotFoundError:
        return [], None
    groups = parse_groups(content.decode('utf-8'))
    connections = []
    text_lines = content.decode("utf-8").splitlines()
    for block in parse_config(content.decode("utf-8")):
        if not block.is_simple_alias:
            continue
        options = block.options
        try:
            port = int(first_value(options, "port", "22"))
        except ValueError as error:
            raise ValueError(f"Invalid port for {block.patterns[0]}") from error
        if not 1 <= port <= 65535:
            raise ValueError(f"Invalid port for {block.patterns[0]}")
        connections.append(SSHConnection(
            alias=block.patterns[0],
            disabled=block.disabled,
            icon=next((line.strip().split(maxsplit=1)[1] for line in text_lines[block.start + 1:block.end]
                       if line.strip().startswith("#SSHMIcon ")), ""),
            tags=next((parse_tags(line.strip()[len(TAGS_MARKER):]) for line in text_lines[block.start + 1:block.end]
                       if line.strip().startswith(TAGS_MARKER + " ")), []),
            group=groups['assignments'].get(block.patterns[0], 'Ungrouped'),
            hostname=first_value(options, "hostname"),
            username=first_value(options, "user"),
            port=port,
            identity_file=first_value(options, "identityfile"),
            identity_files=list(options.get("identityfile", [])),
            extra_options={key: values for key, values in block.raw_options.items()
                           if key not in MANAGED_OPTIONS},
        ))
    return connections, hashlib.sha256(content).hexdigest()
