import json
import pytest
from app.services import group_service as groups


def test_group_lifecycle_and_migration(tmp_path):
    path = tmp_path / 'groups.json'
    assert groups.get_groups(path) == []
    path.write_text(json.dumps({'prod': 'Work'}))
    assert groups.get_groups(path) == ['Work']
    groups.create_group('Personal', path)
    groups.assign_group('dev', 'Personal', path)
    groups.delete_group('Work', path)
    assert groups.get_connection_groups(path) == {'dev': 'Personal'}
    groups.assign_group('dev', 'Ungrouped', path)
    assert groups.load_group_data(path) == {'groups': ['Personal'], 'assignments': {}}
    for name in ('', 'Ungrouped', 'All Connections', 'Personal'):
        with pytest.raises(ValueError):
            groups.create_group(name, path)


def test_invalid_groups_are_preserved(tmp_path):
    path = tmp_path / 'groups.json'
    for content in ('{broken', '[]', '{"groups": [2], "assignments": {}}',
                    '{"groups": [], "assignments": {"prod": "missing"}}'):
        path.write_text(content)
        with pytest.raises(ValueError):
            groups.create_group('Work', path)
        assert path.read_text() == content
