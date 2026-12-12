"""Tag catalog: predefined colors plus custom tags kept in app settings."""
import colorsys
import hashlib
from app.config.tags import PREDEFINED_TAGS, validate_tag, validate_color


def _custom(settings) -> dict[str, str]:
    custom = settings.get('custom_tags', {})
    return {name: color for name, color in custom.items()
            if isinstance(name, str) and isinstance(color, str)} if isinstance(custom, dict) else {}


def all_tags(settings) -> dict[str, str]:
    """Return name → color, predefined first, then custom tags in creation order."""
    tags = dict(PREDEFINED_TAGS)
    for name, color in _custom(settings).items():
        if name.casefold() not in {key.casefold() for key in tags}:
            tags[name] = color
    return tags


def favorite_tags(settings) -> list[str]:
    known = {name.casefold(): name for name in all_tags(settings)}
    favorites = settings.get('favorite_tags', [])
    result = []
    for name in favorites if isinstance(favorites, list) else []:
        canonical = known.get(name.casefold()) if isinstance(name, str) else None
        if canonical and canonical not in result:
            result.append(canonical)
    return result


def tag_color(name: str, settings) -> str:
    """Colors for tags defined elsewhere (e.g. on another machine) are derived from the name."""
    for key, color in all_tags(settings).items():
        if key.casefold() == name.casefold():
            return color
    hue = int(hashlib.sha256(name.casefold().encode()).hexdigest()[:4], 16) % 360 / 360
    return '#' + ''.join(f'{round(channel * 255):02x}' for channel in colorsys.hsv_to_rgb(hue, 0.6, 0.82))


def add_custom_tag(settings, name: str, color: str) -> dict:
    name = validate_tag(name.strip())
    color = validate_color(color)
    if name.casefold() in {key.casefold() for key in all_tags(settings)}:
        raise ValueError('A tag with that name already exists.')
    favorites = favorite_tags(settings)
    return settings | {'custom_tags': _custom(settings) | {name: color}, 'favorite_tags': [*favorites, name]}


def delete_custom_tag(settings, name: str) -> dict:
    if name in PREDEFINED_TAGS:
        raise ValueError('Predefined tags cannot be deleted.')
    custom = {key: value for key, value in _custom(settings).items() if key != name}
    return settings | {'custom_tags': custom,
                       'favorite_tags': [tag for tag in favorite_tags(settings) if tag != name]}


def set_favorite(settings, name: str, favorite: bool, index: int | None = None) -> dict:
    favorites = [tag for tag in favorite_tags(settings) if tag != name]
    if favorite:
        if name not in all_tags(settings):
            raise ValueError('Unknown tag.')
        favorites.insert(len(favorites) if index is None else max(0, min(index, len(favorites))), name)
    return settings | {'favorite_tags': favorites}
