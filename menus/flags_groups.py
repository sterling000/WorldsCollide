# Pure helpers for the pregame Flags menu (menus/flags.py). No rom access, so unit tests can import this.

# the menu's line draw compares line indexes in 8 bits (menus/pregame_track_scroll_area.py), so a menu with more
# than this many lines draws every line past the wrapped count as blank
MAX_LINES = 255

def is_off(value):
    return value is False

def visible_groups(groups):
    """Take (name, options) per flag group and return the same, minus options whose value is off (False).
    A group left with no options is dropped, header and all. Keeps the Flags menu under MAX_LINES."""
    result = []
    for name, options in groups:
        options = [option for option in options if not is_off(option[1])]
        if options:
            result.append((name, options))
    return result
