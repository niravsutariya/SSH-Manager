"""A host has at most one tag, stored in its Host block as a `#SSHMTags Red` comment."""
import re

TAGS_MARKER = '#SSHMTags'
PREDEFINED_TAGS = {
    'Red': '#d0242f',
    'Pink': '#ef8a98',
    'Yellow': '#f8a925',
    'Green': '#4caf50',
    'Blue': '#2f7cf6',
    'Purple': '#6a2bef',
    'Gray': '#8e8e93',
}
_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9 _.-]{0,31}')
_COLOR = re.compile(r'#[0-9A-Fa-f]{6}')


def validate_tag(name) -> str:
    if not isinstance(name, str) or not _NAME.fullmatch(name.strip()) or name != name.strip():
        raise ValueError('Tag names use 1–32 letters, digits, spaces, dots, dashes or underscores.')
    return name


def validate_color(color) -> str:
    if not isinstance(color, str) or not _COLOR.fullmatch(color):
        raise ValueError('Tag colors must be #RRGGBB values.')
    return color.lower()


def validate_tags(tags) -> list[str]:
    if not isinstance(tags, list):
        raise ValueError('Tags must be a list.')
    if len(tags) > 1:
        raise ValueError('A host can have only one tag.')
    for tag in tags:
        validate_tag(tag)
    return tags


def select_tag(current: list[str], name: str) -> list[str]:
    """Choosing the host's tag again clears it; any other tag replaces it."""
    return [] if any(tag.casefold() == name.casefold() for tag in current) else [name]


def parse_tags(value: str) -> list[str]:
    """Parse leniently: in a hand-edited `Red, Blue` comment the first valid name wins."""
    for name in (part.strip() for part in value.split(',')):
        if name and _NAME.fullmatch(name):
            return [name]
    return []


def format_tags(tags: list[str]) -> str:
    return f'{TAGS_MARKER} ' + ', '.join(validate_tags(tags))
