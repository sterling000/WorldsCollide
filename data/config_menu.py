# Pure helpers for the in-game Config menu (no ROM / args access, so unit tests can import this).

def text_position(x, y):
    # BG1 screen A tilemap position word that prefixes config menu text strings,
    # e.g. Bat.Mode {3, 5} = $398F in the US v1.0 ROM
    return 0x3849 + x * 2 + y * 0x40
