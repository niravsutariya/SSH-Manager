"""Coordinate config changes with separate app metadata; report partial failures."""
import hashlib
from pathlib import Path
from app.config.ssh_writer import (_save_connection_unlocked, rename_connection, _load,
                                   check_version, ConfigChangedError, _UNSET)
from app.services.config_lock_service import lock_ssh_config
from app.services import group_service, history_service
from app.services.export_service import import_connections


def rename_managed_connection(old_alias: str, new_alias: str, config_path: Path,
                              groups_path: Path | None = None, history_path: Path | None = None, expected_hash=_UNSET) -> None:
    if old_alias == new_alias:
        return
    group_service.load_group_data(groups_path)
    history_service.load_history(history_path)
    rename_connection(old_alias, new_alias, config_path, expected_hash=expected_hash)
    try:
        group_service.rename_assignment(old_alias, new_alias, groups_path)
        history_service.rename_history(old_alias, new_alias, history_path)
    except (OSError, ValueError) as error:
        raise ValueError(f'Alias renamed in SSH config, but metadata update failed: {error}') from error


def _import_locked(import_path: Path, config_path: Path, groups_path: Path | None = None, expected_hash=_UNSET) -> tuple[int, int]:
    connections = import_connections(import_path)  # Validate the entire document first.
    original, lines, blocks = _load(config_path, expected_hash)
    expected_hash = hashlib.sha256(original).hexdigest() if original is not None else None
    data = group_service.load_group_data(groups_path)
    existing = {pattern.casefold() for block in blocks for pattern in block.patterns}
    added = skipped = 0
    try:
        for connection in connections:
            if connection.alias.casefold() in existing:
                skipped += 1
                continue
            check_version(config_path, expected_hash)
            expected_hash = _save_connection_unlocked(connection, config_path, expected_hash)
            added += 1
            existing.add(connection.alias.casefold())
            if connection.group != 'Ungrouped' and connection.group not in data['groups']:
                group_service.create_group(connection.group, groups_path)
                data['groups'].append(connection.group)
            group_service.assign_group(connection.alias, connection.group, groups_path)
    except ConfigChangedError as error:
        raise ConfigChangedError(f'Import stopped. Saved {added}; skipped {skipped}. Earlier changes remain. {error}') from error
    except (OSError, ValueError) as error:
        raise ValueError(f'Import stopped. Saved {added}; skipped {skipped}. Earlier changes remain. {error}') from error
    return added, skipped


def import_into_config(import_path: Path, config_path: Path, groups_path: Path | None = None,
                       expected_hash=_UNSET) -> tuple[int, int]:
    with lock_ssh_config(config_path):
        check_version(config_path, expected_hash)
        return _import_locked(import_path, config_path, groups_path, expected_hash)
