from memory.space import Allocate, Bank, Reserve, Write
import instruction.asm as asm
import data.text as text
from data.config_menu import text_position

# Config menu extras (-cfgx).
#
# Page 1 of the Config menu is cut from 9 rows to 5:
#   Encounter  On/Off   (new: Off = no random encounters, like a Moogle Charm on every party)
#   Wpn.Procs  On/Off   (new: Off = weapons never randomly cast their spell, e.g. Ragnarok/Illumina,
#                        and Tempest never swaps its hit for Wind Slash)
#   Sound, Cursor, Reequip (moved up, unchanged)
# Bat.Mode, Bat.Speed, Msg.Speed, Cmd.Set, Gauge and Controller are removed and stay at the
# defaults written by settings/config.py (Wait, speed 6, msg 1, Window, gauge on, single).
# Page 2 (Mag.Order, Window, Color) is unchanged.
#
# Both new settings live in the saved config byte $1D4F (part of the SRAM save block). Vanilla
# only uses its low nibble, and only when Controller is "Multiple", which can no longer be chosen.
# Set bit = option Off. Config_4_default (settings/config.py) zeroes the byte on a new game.
#
# Addresses below are file offsets (SNES C0:xxxx = 0x00xxxx, C2 = 0x02xxxx, C3 = 0x03xxxx), from
# the everything8215 ff6 disassembly, verified against the US v1.0 ROM.

CONFIG_EXTRAS = 0x1d4f
NO_ENCOUNTERS_MASK = 0x10
NO_WEAPON_PROCS_MASK = 0x20

# bank C3 menu routines / direct page
DRAW_POS_TEXT = 0x02f9       # draw text at the position stored in its first 2 bytes (Y = ptr)
DRAW_POS_LIST = 0x69ba       # draw list of positioned texts (X = list ptr, Y = list size in bytes)
PLAY_MOVE_SFX = 0x0ea3
TEXT_COLOR = 0x29            # zTextColor
REPEAT_CTRL_HIGH = 0x0b      # zRepCtrlState_H
JOY_RIGHT_HIGH = 0x01
PAGE = 0x4a                  # z4a, current config page (0 = page 1)
ROW = 0x4e                   # z4e, cursor row
COLOR_DEFAULT = 0x20         # bright = selected
COLOR_GRAY = 0x28

DRAW_STEREO_MONO = 0x3c85
DRAW_CURSOR_CONFIG = 0x3cb0
DRAW_REEQUIP_CONFIG = 0x3cdb
CHANGE_STEREO_MONO = 0x3e1a
CHANGE_CURSOR = 0x3e4e
CHANGE_REEQUIP = 0x3e6d
SELECT_NOTHING = 0x2341      # A-button handler that does nothing

PAGE1_ROWS = 5

class ConfigExtras:
    def __init__(self):
        self.encounters_mod()
        self.weapon_procs_mod()
        self.menu_mod()

    def encounters_mod(self):
        # world map (C0:C1FE) and sub-map (C0:C397) random battle checks both read the relic field
        # effects as LDA $11DF / AND #$03 to index their rate tables; bit $02 (Moogle Charm) rows are
        # all zero. When encounters are off, report the Moogle Charm bit instead.
        src = [
            asm.LDA(0x7e0000 + CONFIG_EXTRAS, asm.LNG),   # long: world map enters via EE, data bank unknown
            asm.AND(NO_ENCOUNTERS_MASK, asm.IMM8),
            asm.BEQ("NORMAL"),
            asm.LDA(0x02, asm.IMM8),                      # moogle charm effect
            asm.RTL(),
            "NORMAL",
            asm.LDA(0x11df, asm.ABS),                     # original instructions
            asm.AND(0x03, asm.IMM8),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "config extras encounter check")
        check_encounters = space.start_address_snes

        for start in (0x0c1fe, 0x0c397):
            space = Reserve(start, start + 4, "config extras encounter check hook", asm.NOP())
            space.write(asm.JSL(check_encounters))

    def weapon_procs_mod(self):
        # CheckWeaponSpellCast (C2:363E): C2:3649 LDA $3A89 / BIT #$40 / BEQ skip tests the attacker's
        # weapon "randomly cast" bit. When procs are off, return Z set so the BEQ skips the cast.
        # The proc runs after damage/status are applied, so the normal attack is unaffected.
        src = [
            asm.LDA(0x7e0000 + CONFIG_EXTRAS, asm.LNG),
            asm.AND(NO_WEAPON_PROCS_MASK, asm.IMM8),
            asm.BEQ("NORMAL"),
            asm.LDA(0x00, asm.IMM8),                      # Z set -> no proc
            asm.RTL(),
            "NORMAL",
            asm.LDA(0x3a89, asm.ABS),                     # original instructions
            asm.BIT(0x40, asm.IMM8),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "config extras weapon proc check")
        check_procs = space.start_address_snes

        space = Reserve(0x23649, 0x2364d, "config extras weapon proc hook", asm.NOP())
        space.write(asm.JSL(check_procs))

        # Tempest does not use the "randomly cast" bit: its weapon special effect (C2:3F9F) does
        # JSR Rand / CMP #$80 / BCS skip, then zeroes attack power and casts Wind Slash instead of
        # the hit (50%). When procs are off, return $FF instead of a random number so the BCS
        # always skips and the attack stays a normal hit. Must be in C2 to JMP to Rand.
        RAND = 0x4b5a
        src = [
            asm.LDA(0x7e0000 + CONFIG_EXTRAS, asm.LNG),
            asm.AND(NO_WEAPON_PROCS_MASK, asm.IMM8),
            asm.BEQ("NORMAL"),
            asm.LDA(0xff, asm.IMM8),                      # >= $80 -> no wind slash
            asm.RTS(),
            "NORMAL",
            asm.JMP(RAND, asm.ABS),                       # original JSR Rand (returns to caller)
        ]
        space = Write(Bank.C2, src, "config extras tempest proc check")
        tempest_rand = space.start_address & 0xffff

        space = Reserve(0x23f9f, 0x23fa1, "config extras tempest proc hook")
        space.write(asm.JSR(tempest_rand, asm.ABS))

    def menu_mod(self):
        self.move_existing_rows()
        self.new_text()
        self.draw_mod()
        self.change_mod()
        self.cursor_mod()

    def move_existing_rows(self):
        # move Sound/Cursor/Reequip labels and values up to rows 2-4 (text y 9, 11, 13) by
        # rewriting the position word in front of each vanilla config-only string
        moves = [
            # (position word address, x, new y)
            (0x349df, 3, 9),    # Sound
            (0x34940, 14, 9),   # Stereo
            (0x34949, 22, 9),   # Mono
            (0x3498a, 3, 11),   # Cursor
            (0x34a03, 14, 11),  # Reset
            (0x34950, 22, 11),  # Memory
            (0x349e7, 3, 13),   # Reequip
            (0x34959, 14, 13),  # Optimum
            (0x34a0b, 22, 13),  # Empty
        ]
        for address, x, y in moves:
            space = Reserve(address, address + 1, "config extras move row")
            space.write(text_position(x, y).to_bytes(2, "little"))

    def new_text(self):
        def positioned(string, x, y):
            return [text_position(x, y).to_bytes(2, "little"), text.get_bytes(string, text.TEXT3), 0x00]

        strings = [
            ("encounter_label", "Encounter", 3, 5),
            ("procs_label", "Wpn.Procs", 3, 7),
            ("encounter_on", "On", 14, 5),
            ("encounter_off", "Off", 22, 5),
            ("procs_on", "On", 14, 7),
            ("procs_off", "Off", 22, 7),
        ]
        size = sum(2 + len(s[1]) + 1 for s in strings)
        space = Allocate(Bank.C3, size, "config extras text")
        self.text = {}
        for name, string, x, y in strings:
            self.text[name] = space.next_address & 0xffff
            space.write(*positioned(string, x, y))

        labels = [
            self.text["encounter_label"],
            self.text["procs_label"],
            0x49df,     # Sound
            0x498a,     # Cursor
            0x49e7,     # Reequip
        ]
        space = Allocate(Bank.C3, len(labels) * 2, "config extras label list")
        self.label_list = space.next_address & 0xffff
        for label in labels:
            space.write(label.to_bytes(2, "little"))
        self.label_list_size = len(labels) * 2

    def draw_on_off_src(self, name, mask, on_text, off_text):
        # same shape as vanilla DrawGaugeConfigText: bright = current setting, bit set = Off
        return [
            asm.LDA(CONFIG_EXTRAS, asm.ABS),
            asm.AND(mask, asm.IMM8),
            asm.BEQ(f"{name}_IS_ON"),
            asm.LDA(COLOR_GRAY, asm.IMM8),          # setting is Off: gray "On", bright "Off"
            asm.STA(TEXT_COLOR, asm.DIR),
            asm.LDY(on_text, asm.IMM16),
            asm.JSR(DRAW_POS_TEXT, asm.ABS),
            asm.LDA(COLOR_DEFAULT, asm.IMM8),
            asm.BRA(f"{name}_DRAW_OFF"),
            f"{name}_IS_ON",
            asm.LDA(COLOR_DEFAULT, asm.IMM8),       # setting is On: bright "On", gray "Off"
            asm.STA(TEXT_COLOR, asm.DIR),
            asm.LDY(on_text, asm.IMM16),
            asm.JSR(DRAW_POS_TEXT, asm.ABS),
            asm.LDA(COLOR_GRAY, asm.IMM8),
            f"{name}_DRAW_OFF",
            asm.STA(TEXT_COLOR, asm.DIR),
            asm.LDY(off_text, asm.IMM16),
            asm.JSR(DRAW_POS_TEXT, asm.ABS),
            asm.RTS(),
        ]

    def draw_mod(self):
        src = self.draw_on_off_src("ENC", NO_ENCOUNTERS_MASK, self.text["encounter_on"], self.text["encounter_off"])
        space = Write(Bank.C3, src, "config extras draw encounter setting")
        self.draw_encounters = space.start_address & 0xffff

        src = self.draw_on_off_src("PROCS", NO_WEAPON_PROCS_MASK, self.text["procs_on"], self.text["procs_off"])
        space = Write(Bank.C3, src, "config extras draw weapon procs setting")
        self.draw_procs = space.start_address & 0xffff

        # DrawConfigMenu (C3:389E): replace the page 1 label lists and the 9 value draws, from
        # C3:38D7 (ldx #ConfigLabelTextList2) through C3:3914 (jsr DrawCtrlConfigText).
        # The preceding lda #TEAL / sta zTextColor still sets the label color.
        space = Reserve(0x338d7, 0x33914, "config extras draw page 1", asm.NOP())
        space.write(
            asm.LDX(self.label_list, asm.IMM16),
            asm.LDY(self.label_list_size, asm.IMM16),
            asm.JSR(DRAW_POS_LIST, asm.ABS),
            asm.JSR(self.draw_encounters, asm.ABS),
            asm.JSR(self.draw_procs, asm.ABS),
            asm.JSR(DRAW_STEREO_MONO, asm.ABS),
            asm.JSR(DRAW_CURSOR_CONFIG, asm.ABS),
            asm.JSR(DRAW_REEQUIP_CONFIG, asm.ABS),
        )

    def change_on_off_src(self, mask, draw):
        # same shape as vanilla ChangeConfigOption_04 (gauge): left = On (clear), right = Off (set)
        return [
            asm.JSR(PLAY_MOVE_SFX, asm.ABS),
            asm.LDA(REPEAT_CTRL_HIGH, asm.DIR),
            asm.BIT(JOY_RIGHT_HIGH, asm.IMM8),
            asm.BNE("SET"),
            asm.LDA(mask, asm.IMM8),
            asm.TRB(CONFIG_EXTRAS, asm.ABS),
            asm.JMP(draw, asm.ABS),
            "SET",
            asm.LDA(mask, asm.IMM8),
            asm.TSB(CONFIG_EXTRAS, asm.ABS),
            asm.JMP(draw, asm.ABS),
        ]

    def change_mod(self):
        space = Write(Bank.C3, self.change_on_off_src(NO_ENCOUNTERS_MASK, self.draw_encounters),
                      "config extras change encounter setting")
        change_encounters = space.start_address & 0xffff

        space = Write(Bank.C3, self.change_on_off_src(NO_WEAPON_PROCS_MASK, self.draw_procs),
                      "config extras change weapon procs setting")
        change_procs = space.start_address & 0xffff

        # page 1 left/right handler table (C3:3D43, 9 entries; rows 5-8 are now unreachable)
        handlers = [change_encounters, change_procs, CHANGE_STEREO_MONO, CHANGE_CURSOR, CHANGE_REEQUIP]
        space = Reserve(0x33d43, 0x33d43 + len(handlers) * 2 - 1, "config extras page 1 change handlers")
        for handler in handlers:
            space.write(handler.to_bytes(2, "little"))

        # page 1 A button handler table (C3:234A): vanilla opens the Short command arrange menu on
        # row 3 and the per-character controller menu on row 8. Make every page 1 row do nothing.
        space = Reserve(0x3234a, 0x3235b, "config extras page 1 select handlers")
        for _ in range(9):
            space.write(SELECT_NOTHING.to_bytes(2, "little"))

    def cursor_mod(self):
        # page 1 cursor properties (C3:3867 81 00 00 01 09): max rows 9 -> 5. The first 5 cursor
        # positions (C3:386C) already line up with text rows 5, 7, 9, 11, 13.
        space = Reserve(0x3386b, 0x3386b, "config extras page 1 rows")
        space.write(PAGE1_ROWS)

        # pressing down on the last page 1 row scrolls to page 2 (C3:22CE lda z4e / cmp #$08 /
        # bne). Page 2 has 6 rows, so row 4 now exists there too: also require page 1.
        src = [
            asm.LDA(PAGE, asm.DIR),
            asm.BNE("RETURN"),                  # page 2: Z clear -> caller's bne skips the scroll
            asm.LDA(ROW, asm.DIR),
            asm.CMP(PAGE1_ROWS - 1, asm.IMM8),
            "RETURN",
            asm.RTS(),
        ]
        space = Write(Bank.C3, src, "config extras last page 1 row check")
        last_row_check = space.start_address & 0xffff

        space = Reserve(0x322ce, 0x322d1, "config extras scroll down check", asm.NOP())
        space.write(asm.JSR(last_row_check, asm.ABS))

        # scrolling up from page 2 puts the cursor on the last page 1 row (C3:3A40 lda #$08)
        space = Reserve(0x33a41, 0x33a41, "config extras scroll up row")
        space.write(PAGE1_ROWS - 1)

        self.order_swap_mod()

    def order_swap_mod(self):
        # Main menu Order (C3:24F8): swapping two party members also swaps their controller
        # assignments. It unpacks the low nibble of $1D4F, swaps two entries, rebuilds the nibble and
        # ends with STA $1D4F (C3:2533), which zeroed the Encounter/Wpn.Procs bits. Keep the high
        # nibble instead. A is 8-bit here.
        src = [
            asm.PHA(),                          # rebuilt controller nibble
            asm.LDA(CONFIG_EXTRAS, asm.ABS),
            asm.AND(0xf0, asm.IMM8),            # keep the extra settings
            asm.ORA(0x01, asm.S),
            asm.STA(CONFIG_EXTRAS, asm.ABS),
            asm.PLA(),
            asm.RTS(),
        ]
        space = Write(Bank.C3, src, "config extras order swap keep settings")
        keep_settings = space.start_address & 0xffff

        space = Reserve(0x32533, 0x32535, "config extras order swap store")
        space.write(asm.JSR(keep_settings, asm.ABS))
