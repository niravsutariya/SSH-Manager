import json
from datetime import datetime, timedelta, timezone
from app.config.ssh_parser import parse_config
from app.config.ssh_writer import validate_alias
from dataclasses import fields
from pathlib import Path
from app.models.connection import SSHConnection
from app.config.ssh_writer import validate_connection
from app.services.group_service import validate_group
from app.utils.json_storage import write_json


def export_connections(connections: list[SSHConnection], export_path: Path) -> None:
    write_json(export_path, {'format': 'ssh-manager-connections', 'version': 1,
                             'connections': [connection.to_dict() for connection in connections]})


def import_connections(import_path: Path) -> list[SSHConnection]:
    data = json.loads(import_path.read_text(encoding='utf-8'))
    if (not isinstance(data, dict) or data.get('format') != 'ssh-manager-connections'
            or type(data.get('version')) is not int or data['version'] != 1
            or not isinstance(data.get('connections'), list)):
        raise ValueError('Unsupported SSH Manager export format or version.')
    connections = []
    names = {field.name for field in fields(SSHConnection)}
    for index, record in enumerate(data['connections'], 1):
        if not isinstance(record, dict) or 'alias' not in record or set(record) - names:
            raise ValueError(f'Invalid connection record {index}.')
        connection = SSHConnection(**record)
        validate_connection(connection)
        if connection.group != 'Ungrouped':
            validate_group(connection.group)
        connections.append(connection)
    return connections


def export_host_config(alias: str, config_path: Path) -> str:
    """Copy a saved host block, preserving its directives and disabled state."""
    validate_alias(alias)
    content = config_path.read_text(encoding='utf-8')
    blocks = [block for block in parse_config(content) if alias in block.patterns]
    if len(blocks) != 1 or not blocks[0].is_simple_alias:
        raise ValueError('Sharing requires a unique simple Host block. Save the host and refresh first.')
    block = blocks[0]
    lines = content.splitlines(keepends=True)[block.start:block.end]
    # Group UUIDs and ordering refer to this installation, not the shared host.
    body = ''.join(line for line in lines if not line.strip().startswith(
        ('#SSHMGroup', '#SSHMOrder', '#SSHM_GROUP:', '#SSHM_LEGACY_GROUPS_MIGRATED', '#SSHMIcon', '#SSHMTags')))
    timestamp = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime('%d %b %Y %I:%M %p')
    return f'# Export from SSH Manager {timestamp} IST\n' + body.rstrip() + '\n'
