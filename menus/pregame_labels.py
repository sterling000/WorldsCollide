"""The pregame menu's header labels: no ROM writes at import, so bump_version.py and tests can use it."""

# The pregame menu's header labels, row 2 of the BG3 tilemap (positions are $7849 + row * $40 + column * 2): the title
# covers columns 2-20 and "v" + the version is right-aligned to end at column 29, so 8 characters (columns 22-29) leave
# column 21 blank between them.
TITLE = "FFVI Worlds Collide"
MAX_VERSION_CHARS = 8
LABELS_SIZE = (2 + len(TITLE) + 1) + (2 + MAX_VERSION_CHARS + 1)   # each label: position, text, end byte

def title_version(version_text = None):
    """"v" + the version as the pregame menu draws it; raises if it would not fit next to the title."""
    if version_text is None:
        import version
        version_text = version.__version__
    result = "v" + version_text.split(' ')[0] # remove substrings such as ' (dev)'
    if len(result) > MAX_VERSION_CHARS:
        raise ValueError(f"pregame menu version {result!r} is {len(result)} characters; at most {MAX_VERSION_CHARS} fit")
    return result
