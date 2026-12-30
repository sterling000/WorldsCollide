from memory.space import Bank, Reserve, Write
import data.event_bit as event_bit
import instruction.asm as asm
import args

class _SummonCommand:
    '''-scmd: the unused Possess command (28) becomes Summon, a list of esper summons any character can cast.

    Picking Summon opens the Lore window over a summon list built for the current character. Each
    row shows a summon's attack name (Bolt Fist, Inferno, ...) and its MP cost. Ramuh, Ifrit, Shiva
    and Maduin are always listed. Once SUMMON_UNLOCKED is set (the tile in Esper Mountain's statue
    room, event/esper_mountain.py) every esper the party owns ($1a69-$1a6c) is listed too. Nothing
    has to be equipped. The chosen row is queued as the vanilla Summon command (25) with an explicit
    esper index, so the attack runs the same code as an equipped esper's summon.

    A character with Summon in their command list ignores the once-per-battle esper limit for every
    summon they cast, including an equipped esper cast from Magic. Everyone else keeps the limit,
    unless -ems lifts it for everyone.

    Banks C1 and C2 are almost full with the full seed flag set, so every routine lives in F0. The
    battle code only gets JSLs written over vanilla instructions, plus 13 bytes of C1 stubs for the
    two command-menu table entries.

    RAM: the list, the mode flag and scratch live in $7eee00-$7eee93, in the gap between the battle
    graphics RAM (ends $7eecf0) and the world map's saved Mode 7 variables ($7ef120-$7ef7ff).

    C1 (battle menu, A 8 bit, X/Y 16 bit, DB = $7e):
        C1/7CE9 InitCmdSelectTbl: entry 12 (Lore) -> stub that clears the mode flag, then InitLoreSelect
                                  entry 28 (Possess) -> stub that builds the list, then InitLoreSelect
        C1/4D85 DrawLoreListText  ADC f:CharSpellListPtrs,x   } in summon mode both point the Lore
        C1/840A get_learning_poi  ADC f:CharSpellListPtrs,x   } list ($216a) at the summon list
        C1/8333 LORE_SELECT       LDA $891f,y / CMP #$14      max scroll position (Lore has 24 rows)
        C1/6670 ListTextCmd_19    LDA f:AttackName+580,x      lore names -> esper attack names

    C2 (battle engine):
        C2/4DA0 FixPlayerAttack   LDA $3018,y / TSB $3f2e     the once-per-battle esper bit
        C2/4F2E GetMPCost         spell list lookup: every esper attack maps ($3084) to the caster's equipped
                                  esper entry, so a summon costs that esper's MP ($ff with none). A summon
                                  now costs its own attack's MP, adjusted as CalcMPCost
        battle/keep_battle_mp.py  a Summon user keeps their MP even without Magic or Lore
    '''

    POSSESS = 28
    SUMMON = 25
    LORE = 12
    ESPER_COUNT = 27
    ALWAYS_AVAILABLE = [0, 1, 2, 6] # ramuh, ifrit, shiva, maduin
    FIRST_GENJU_ATTACK = 0x36

    # list: 27 espers + 3 blank rows, so the last 4 rows on screen always exist
    LIST_ROWS = 30
    LIST = 0xee00
    FLAG = 0xee80           # word: low byte 1 in summon mode, high byte always 0
    MAX_SCROLL = 0xee82
    ESPER = 0xee84          # loop variables
    COUNT = 0xee85
    MP_LIMIT = 0xee86       # current mp + 1, capped at 255 (as C2/5763 UpdateEnabledMagic)
    IMP = 0xee87
    RELICS = 0xee88
    UNLOCKED = 0xee89
    PROP_OFFSET = 0xee8a    # word
    ROW = 0xee8c            # word
    TEMP = 0xee8e           # word
    OWNED = 0xee90          # 4 bytes, shifted right one esper at a time

    # vanilla RAM
    LORE_LIST = 0x216a      # wSpellListLore: AttackID, Disabled, Flags, MPCost
    MENU_CHARACTER = 0x62ca
    LORE_SCROLL = 0x891f    # per character
    ACTION_COMMAND = 0x2baf # wPlayerActionBuf::BattleCmd,y
    CURRENT_MP = 0x3c08     # per battle slot (word)
    STATUS1 = 0x3ee4
    IMP_STATUS = 0x20
    RELIC_EFFECTS3 = 0x3c45
    MP_COST_HALF = 0x20     # gold hairpin
    MP_COST_1 = 0x40        # economizer
    ESPERS_OWNED = 0x1a69
    COMMAND_LISTS = 0x202e  # 4 commands x 3 bytes per character
    TARGET_MASK = 0x3018
    SUMMONED_ESPER = 0x3f2e
    SPELL_LIST_INDEX = 0x3084
    COMMAND = 0x3a7a
    ATTACK = 0x3a7b

    # vanilla ROM
    INIT_CMD_SELECT_TABLE = 0x17ce9
    INIT_LORE_SELECT = 0x58ed
    CHAR_SPELL_LIST_PTRS = 0xc14b5f
    LORE_NAMES = 0xe6f9fd   # AttackName + 58 * 10
    GENJU_ATTACK_NAMES = 0xe6fe8f
    MAGIC_PROP = 0xc46ac0   # 14 bytes per attack: targeting +0, mp +5
    MAGIC_PROP_SIZE = 14
    LORE_MAX_SCROLL = 0x14

    DRAW_LORE_POINTER = (0x14d85, 0x14d88)
    LORE_ENTRY_POINTER = (0x1840a, 0x1840d)
    LORE_MAX_SCROLL_CHECK = (0x18333, 0x18337)
    LORE_NAME_LOAD = (0x16670, 0x16673)  # after LDX $30 at C1/666E; the loop branches back here
    SUMMONED_ESPER_BIT = (0x24da0, 0x24da5)
    MP_COST_LOOKUP = (0x24f2e, 0x24f37)
    MP_COST_RETURN_DISTANCE = 0x20 # BCS at C2/4F32 -> C2/4F54 (PLP / PLX / RTS)

    COMMAND_NAMES = 0x18cea0
    COMMAND_NAME_SIZE = 7

    def __init__(self):
        if not args.summon_command:
            return

        self.command_name()
        self.command_menu()
        self.lore_window()
        self.mp_cost()
        if not args.esper_multi_summon:
            self.multi_summon()

    def command_name(self):
        # copy "Summon" from the unused vanilla Summon command's name
        from memory.space import Space
        source = self.COMMAND_NAMES + self.SUMMON * self.COMMAND_NAME_SIZE
        name = Space.rom.get_bytes(source, self.COMMAND_NAME_SIZE)
        start = self.COMMAND_NAMES + self.POSSESS * self.COMMAND_NAME_SIZE
        space = Reserve(start, start + self.COMMAND_NAME_SIZE - 1, "summon command name")
        space.write(list(name))

    def add_row(self):
        # A 8 bit, X/Y 16 bit: writes esper ESPER to list row ROW, then advances ROW and COUNT
        src = [
            asm.LDX(self.PROP_OFFSET, asm.ABS),
            asm.LDA(self.MAGIC_PROP + 5, asm.LNG_X),     # mp cost, adjusted as C2/5736 CalcMPCost
            asm.STA(self.TEMP, asm.ABS),
            asm.LDA(self.RELICS, asm.ABS),
            asm.AND(self.MP_COST_HALF, asm.IMM8),
            asm.BEQ("NO_HALF_MP"),
            asm.LDA(self.TEMP, asm.ABS),
            asm.INC(),
            asm.LSR(),
            asm.STA(self.TEMP, asm.ABS),
            "NO_HALF_MP",
            asm.LDA(self.RELICS, asm.ABS),
            asm.AND(self.MP_COST_1, asm.IMM8),
            asm.BEQ("NO_1_MP"),
            asm.LDA(0x01, asm.IMM8),
            asm.STA(self.TEMP, asm.ABS),
            "NO_1_MP",

            asm.LDX(self.ROW, asm.ABS),
            asm.LDA(self.ESPER, asm.ABS),
            asm.STA(0x0000, asm.ABS_X),                  # attack: esper index
            asm.LDA(self.IMP, asm.ABS),
            asm.BNE("DISABLED"),
            asm.LDA(self.TEMP, asm.ABS),
            asm.CMP(self.MP_LIMIT, asm.ABS),
            asm.BCS("DISABLED"),                         # costs more than current mp
            asm.LDA(0x00, asm.IMM8),
            asm.BRA("DISABLED_SET"),
            "DISABLED",
            asm.LDA(0x80, asm.IMM8),
            "DISABLED_SET",
            asm.STA(0x0001, asm.ABS_X),
            asm.LDA(self.TEMP, asm.ABS),
            asm.STA(0x0003, asm.ABS_X),
            asm.LDX(self.PROP_OFFSET, asm.ABS),
            asm.LDA(self.MAGIC_PROP, asm.LNG_X),         # targeting
            asm.LDX(self.ROW, asm.ABS),
            asm.STA(0x0002, asm.ABS_X),
            asm.INX(),
            asm.INX(),
            asm.INX(),
            asm.INX(),
            asm.STX(self.ROW, asm.ABS),
            asm.INC(self.COUNT, asm.ABS),

            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "summon command add row")
        return space.start_address_snes

    def build_list(self):
        # entered from the Possess stub in InitCmdSelect: A 8 bit, X/Y 16 bit, Y = action buffer offset
        add_row = self.add_row()
        src = [
            asm.PHP(),
            asm.SEP(0x20),
            asm.REP(0x10),
            asm.PHX(),
            asm.PHY(),

            asm.LDA(self.SUMMON, asm.IMM8),
            asm.STA(self.ACTION_COMMAND, asm.ABS_Y),     # queue a vanilla summon
            asm.LDA(0x01, asm.IMM8),
            asm.STA(self.FLAG, asm.ABS),
            asm.STZ(self.FLAG + 1, asm.ABS),

            asm.REP(0x20),
            asm.LDA(self.MENU_CHARACTER, asm.ABS),
            asm.AND(0x0003, asm.IMM16),
            asm.ASL(),
            asm.TAX(),                                     # x = battle slot
            asm.SEP(0x20),

            asm.LDA(self.CURRENT_MP + 1, asm.ABS_X),
            asm.BNE("MP_CAPPED"),
            asm.LDA(self.CURRENT_MP, asm.ABS_X),
            asm.INC(),
            asm.BNE("MP_LIMIT_SET"),
            "MP_CAPPED",
            asm.LDA(0xff, asm.IMM8),
            "MP_LIMIT_SET",
            asm.STA(self.MP_LIMIT, asm.ABS),
            asm.LDA(self.STATUS1, asm.ABS_X),
            asm.AND(self.IMP_STATUS, asm.IMM8),
            asm.STA(self.IMP, asm.ABS),
            asm.LDA(self.RELIC_EFFECTS3, asm.ABS_X),
            asm.STA(self.RELICS, asm.ABS),

            asm.LDA(event_bit.address(event_bit.SUMMON_UNLOCKED), asm.ABS),
            asm.AND(1 << event_bit.bit(event_bit.SUMMON_UNLOCKED), asm.IMM8),
            asm.BEQ("UNLOCKED_SET"),
            asm.LDA(0x01, asm.IMM8),
            "UNLOCKED_SET",
            asm.STA(self.UNLOCKED, asm.ABS),

            asm.REP(0x20),
            asm.LDA(self.ESPERS_OWNED, asm.ABS),
            asm.STA(self.OWNED, asm.ABS),
            asm.LDA(self.ESPERS_OWNED + 2, asm.ABS),
            asm.STA(self.OWNED + 2, asm.ABS),
            asm.LDA(self.FIRST_GENJU_ATTACK * self.MAGIC_PROP_SIZE, asm.IMM16),
            asm.STA(self.PROP_OFFSET, asm.ABS),
            asm.LDA(self.LIST, asm.IMM16),
            asm.STA(self.ROW, asm.ABS),
            asm.SEP(0x20),
            asm.STZ(self.ESPER, asm.ABS),
            asm.STZ(self.COUNT, asm.ABS),

            "NEXT_ESPER",
            asm.LSR(self.OWNED + 3, asm.ABS),            # carry = esper owned
            asm.ROR(self.OWNED + 2, asm.ABS),
            asm.ROR(self.OWNED + 1, asm.ABS),
            asm.ROR(self.OWNED, asm.ABS),
            asm.LDA(0x00, asm.IMM8),
            asm.ROL(),
            asm.AND(self.UNLOCKED, asm.ABS),
            asm.BNE("ADD_ROW"),
            asm.LDA(self.ESPER, asm.ABS),
        ]
        for esper in self.ALWAYS_AVAILABLE:
            src += [
                asm.CMP(esper, asm.IMM8),
                asm.BEQ("ADD_ROW"),
            ]
        src += [
            asm.BRA("SKIP_ROW"),

            "ADD_ROW",
            asm.JSL(add_row),

            "SKIP_ROW",
            asm.REP(0x21),                               # 16 bit A, clear carry
            asm.LDA(self.PROP_OFFSET, asm.ABS),
            asm.ADC(self.MAGIC_PROP_SIZE, asm.IMM16),
            asm.STA(self.PROP_OFFSET, asm.ABS),
            asm.SEP(0x20),
            asm.INC(self.ESPER, asm.ABS),
            asm.LDA(self.ESPER, asm.ABS),
            asm.CMP(self.ESPER_COUNT, asm.IMM8),
            asm.BNE("NEXT_ESPER"),

            asm.LDA(self.COUNT, asm.ABS),                # max scroll = rows - 4, at least 0
            asm.SEC(),
            asm.SBC(0x04, asm.IMM8),
            asm.BCS("MAX_SCROLL_SET"),
            asm.LDA(0x00, asm.IMM8),
            "MAX_SCROLL_SET",
            asm.STA(self.MAX_SCROLL, asm.ABS),

            "BLANK_ROW",
            asm.LDA(self.COUNT, asm.ABS),
            asm.CMP(self.LIST_ROWS, asm.IMM8),
            asm.BCS("LIST_DONE"),
            asm.LDX(self.ROW, asm.ABS),
            asm.LDA(0xff, asm.IMM8),
            asm.STA(0x0000, asm.ABS_X),                  # no attack: drawn blank
            asm.LDA(0x80, asm.IMM8),
            asm.STA(0x0001, asm.ABS_X),                  # disabled
            asm.STZ(0x0002, asm.ABS_X),
            asm.STZ(0x0003, asm.ABS_X),
            asm.INX(),
            asm.INX(),
            asm.INX(),
            asm.INX(),
            asm.STX(self.ROW, asm.ABS),
            asm.INC(self.COUNT, asm.ABS),
            asm.BRA("BLANK_ROW"),
            "LIST_DONE",

            # the scroll position is shared with Lore: keep it inside the summon list
            asm.REP(0x20),
            asm.LDA(self.MENU_CHARACTER, asm.ABS),
            asm.AND(0x0003, asm.IMM16),
            asm.TAY(),
            asm.SEP(0x20),
            asm.LDA(self.LORE_SCROLL, asm.ABS_Y),
            asm.CMP(self.MAX_SCROLL, asm.ABS),
            asm.BCC("SCROLL_OK"),
            asm.LDA(self.MAX_SCROLL, asm.ABS),
            asm.STA(self.LORE_SCROLL, asm.ABS_Y),
            "SCROLL_OK",

            asm.PLY(),
            asm.PLX(),
            asm.PLP(),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "summon command build list")
        return space.start_address_snes

    def command_menu(self):
        build_list = self.build_list()

        space = Write(Bank.C1, [
            asm.JSL(build_list),
            asm.JMP(self.INIT_LORE_SELECT, asm.ABS),
        ], "summon command open summon list")
        open_summon = space.start_address_snes & 0xffff

        space = Write(Bank.C1, [
            asm.STZ(self.FLAG, asm.ABS),
            asm.JMP(self.INIT_LORE_SELECT, asm.ABS),
        ], "summon command open lore list")
        open_lore = space.start_address_snes & 0xffff

        for command, address in [(self.LORE, open_lore), (self.POSSESS, open_summon)]:
            start = self.INIT_CMD_SELECT_TABLE + command * 2
            space = Reserve(start, start + 1, "summon command menu table")
            space.write(list(address.to_bytes(2, "little")))

    def lore_window(self):
        # A 16 bit, carry clear, A = row * 4; returns the row's offset from the Lore list
        src = [
            asm.PHA(),
            asm.LDA(self.FLAG, asm.ABS),
            asm.AND(0x00ff, asm.IMM16),
            asm.BEQ("LORE"),
            asm.PLA(),
            asm.CLC(),
            asm.ADC((self.LIST - self.LORE_LIST) & 0xffff, asm.IMM16),
            asm.RTL(),
            "LORE",
            asm.PLA(),
            asm.CLC(),
            asm.ADC(self.CHAR_SPELL_LIST_PTRS, asm.LNG_X),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "summon command list pointer")
        list_pointer = space.start_address_snes
        for start, end in [self.DRAW_LORE_POINTER, self.LORE_ENTRY_POINTER]:
            space = Reserve(start, end, "summon command list pointer")
            space.write(asm.JSL(list_pointer))

        # A 8 bit, Y = menu character; returns the flags of comparing the scroll position to its maximum
        src = [
            asm.LDA(self.FLAG, asm.ABS),
            asm.BEQ("LORE"),
            asm.LDA(self.LORE_SCROLL, asm.ABS_Y),
            asm.CMP(self.MAX_SCROLL, asm.ABS),
            asm.RTL(),
            "LORE",
            asm.LDA(self.LORE_SCROLL, asm.ABS_Y),
            asm.CMP(self.LORE_MAX_SCROLL, asm.IMM8),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "summon command max scroll")
        max_scroll = space.start_address_snes
        space = Reserve(*self.LORE_MAX_SCROLL_CHECK, "summon command max scroll", asm.NOP())
        space.write(asm.JSL(max_scroll))

        # X = name * 10 + letter; returns the letter
        src = [
            asm.LDA(self.FLAG, asm.ABS),
            asm.BNE("SUMMON"),
            asm.LDA(self.LORE_NAMES, asm.LNG_X),
            asm.RTL(),
            "SUMMON",
            asm.LDA(self.GENJU_ATTACK_NAMES, asm.LNG_X),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "summon command attack names")
        attack_name = space.start_address_snes
        space = Reserve(*self.LORE_NAME_LOAD, "summon command attack names")
        space.write(asm.JSL(attack_name))

    def mp_cost(self):
        # A 8 bit (B = 0), X/Y 16 bit, A = attack, X = attacker
        # carry clear: A = spell list index, vanilla continues; carry set: A = mp cost, GetMPCost returns it
        src = [
            asm.PHA(),
            asm.LDA(self.COMMAND, asm.ABS),
            asm.CMP(self.SUMMON, asm.IMM8),
            asm.BEQ("SUMMON"),
            asm.PLA(),

            asm.PHX(),                                   # vanilla
            asm.TAX(),
            asm.LDA(self.SPELL_LIST_INDEX, asm.ABS_X),
            asm.PLX(),
            asm.CMP(0xff, asm.IMM8),
            asm.BEQ("NOT_IN_LIST"),
            asm.CLC(),
            asm.RTL(),

            "NOT_IN_LIST",
            asm.LDA(0xff, asm.IMM8),                     # vanilla: no cost (A = 0, B = $ff)
            asm.XBA(),
            asm.LDA(0x00, asm.IMM8),
            asm.SEC(),
            asm.RTL(),

            "SUMMON",                                    # any summon: its own attack's mp
            asm.PLA(),
            asm.PHX(),
            asm.REP(0x20),
            asm.LDA(self.ATTACK, asm.ABS),
            asm.AND(0x00ff, asm.IMM16),
            asm.ASL(),
            asm.STA(self.TEMP, asm.ABS),                 # attack * 2
            asm.ASL(),
            asm.ASL(),
            asm.ASL(),                                   # attack * 16
            asm.SEC(),
            asm.SBC(self.TEMP, asm.ABS),
            asm.TAX(),                                   # attack * 14
            asm.SEP(0x20),
            asm.LDA(self.MAGIC_PROP + 5, asm.LNG_X),
            asm.PLX(),
            asm.XBA(),                                   # adjusted as C2/5736 CalcMPCost
            asm.LDA(self.RELIC_EFFECTS3, asm.ABS_X),
            asm.BIT(self.MP_COST_HALF, asm.IMM8),
            asm.BEQ("NO_HALF_MP"),
            asm.XBA(),
            asm.INC(),
            asm.LSR(),
            asm.XBA(),
            "NO_HALF_MP",
            asm.BIT(self.MP_COST_1, asm.IMM8),
            asm.BEQ("NO_1_MP"),
            asm.XBA(),
            asm.LDA(0x01, asm.IMM8),
            asm.XBA(),
            "NO_1_MP",
            asm.XBA(),
            asm.SEC(),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "summon command mp cost")
        mp_cost = space.start_address_snes

        space = Reserve(*self.MP_COST_LOOKUP, "summon command mp cost", asm.NOP())
        space.write(
            asm.JSL(mp_cost),
            asm.BCS(self.MP_COST_RETURN_DISTANCE),
        )

    def multi_summon(self):
        # A 8 bit, Y = attacker (index size unknown, so no immediate index compares). X and the high
        # byte of A (the esper, used by FixPlayerAttack after its PLA) must survive
        src = [
            asm.XBA(),
            asm.PHA(),
            asm.XBA(),
            asm.PHX(),
            asm.TYA(),
            asm.CMP(0x08, asm.IMM8),
            asm.BCS("LIMIT"),                            # a monster
            asm.REP(0x20),
            asm.TYA(),
            asm.AND(0x00ff, asm.IMM16),
            asm.ASL(),
            asm.STA(self.TEMP, asm.ABS),                 # slot * 2
            asm.ASL(),
            asm.CLC(),
            asm.ADC(self.TEMP, asm.ABS),
            asm.TAX(),                                   # slot * 6 = character * 12
            asm.SEP(0x20),
        ]
        for command_slot in range(4):
            src += [
                asm.LDA(self.COMMAND_LISTS + command_slot * 3, asm.ABS_X),
                asm.CMP(self.POSSESS, asm.IMM8),
                asm.BEQ("NO_LIMIT"),
            ]
        src += [
            "LIMIT",
            asm.LDA(self.TARGET_MASK, asm.ABS_Y),
            asm.TSB(self.SUMMONED_ESPER, asm.ABS),
            "NO_LIMIT",
            asm.PLX(),
            asm.XBA(),
            asm.PLA(),
            asm.XBA(),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "summon command multi summon")
        multi_summon = space.start_address_snes

        space = Reserve(*self.SUMMONED_ESPER_BIT, "summon command multi summon", asm.NOP())
        space.write(asm.JSL(multi_summon))

_SummonCommand()
