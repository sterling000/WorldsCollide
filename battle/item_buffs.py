from memory.space import Bank, Reserve, Write
import instruction.asm as asm
import args

class _ItemBuffs:
    '''Battle code for the item buffs: Berserk adds vigor (-bzv) and Sniper/Hawk Eye hit harder more often (-snp).
    The data-only buffs are in data/item_buffs.py.

    A physical attack copies the attacker's vigor * 2 ($3b2c,x, set at battle start) into $11ae, the stat the damage
    formula uses, in two places:

        C2/29A0  LDA $3b2c,x / STA $11ae     Fight, Capture and Jump (_magicpunch), and Umaro's Fight
        C2/17DE  LDA $3b2c,x / STA $11ae     Umaro's tackle and throw (InitUmaroAttack; Storm is magic)

    -bzv N replaces both with a JSL to one F0 routine that adds N * 2 (capped at 255) when the attacker is a party
    member ($3b2c,x index < 8) with Berserk (status 2 $3ee5,x bit $10). Berserk from any source counts; monsters
    never get it. A Berserk character can only pick Fight, Capture, Rage, Jump or Magitek (BerserkCmdTbl), so Fight
    and Jump are the physical attacks that matter. Desperation attacks and the other skills read vigor elsewhere
    (C2/2955) and get no bonus. Vanilla Berserk also gives +50% physical damage, which still applies.

    Sniper and Hawk Eye (weapon special effect $08, C2/38FE) give +50% damage, or +200% to a Floating target when the
    command is Fight, on a coin flip:

        C2/38FE  JSR RandCarry        carry = random bit
        C2/3901  BCC C2/38FD          1/2 chance to return
        C2/3903  INC $bc              +50% damage

    -snp P replaces those 7 bytes with JSL / BCC C2/38FD / NOP. The F0 routine rolls a random byte the way Rand
    (C2/4B5A) does and returns carry set, after the INC $bc, when it is below P% of 256.
    '''

    MAGICPUNCH_VIGOR_START = 0x0229a0   # LDA $3b2c,x / STA $11ae
    MAGICPUNCH_VIGOR_END = 0x0229a5
    UMARO_VIGOR_START = 0x0217de        # LDA $3b2c,x / STA $11ae
    UMARO_VIGOR_END = 0x0217e3
    VIGOR2 = 0x3b2c                     # vigor * 2
    ATTACK_STAT = 0x11ae
    STATUS2 = 0x3ee5
    BERSERK = 0x10
    FIRST_MONSTER_SLOT = 0x08

    STRONG_VS_FLYING_START = 0x0238fe   # JSR RandCarry / BCC C2/38FD / INC $bc
    STRONG_VS_FLYING_END = 0x023904
    RETURN_BRANCH = 0xf9                # BCC at C2/3902 back to the RTS at C2/38FD
    DAMAGE_MULTIPLIER = 0xbc
    RNG_INDEX = 0xbe
    RNG_TABLE = 0xc0fd00

    def __init__(self):
        if args.berserk_vigor is not None:
            self.berserk_vigor(args.berserk_vigor)

        if args.sniper_chance is not None:
            self.sniper_chance(args.sniper_chance)

    def berserk_vigor(self, vigor):
        # entered with 8 bit A, X = attacker; must store the attack stat in $11ae
        src = [
            asm.PHP(),
            asm.SEP(0x30),
            asm.LDA(self.VIGOR2, asm.ABS_X),
            asm.CPX(self.FIRST_MONSTER_SLOT, asm.IMM8),
            asm.BCS("STORE"),
            asm.PHA(),
            asm.LDA(self.STATUS2, asm.ABS_X),
            asm.AND(self.BERSERK, asm.IMM8),
            asm.BEQ("NOT_BERSERK"),
            asm.PLA(),
            asm.CLC(),
            asm.ADC(min(vigor * 2, 0xff), asm.IMM8),
            asm.BCC("STORE"),
            asm.LDA(0xff, asm.IMM8),
            asm.BRA("STORE"),

            "NOT_BERSERK",
            asm.PLA(),

            "STORE",
            asm.STA(self.ATTACK_STAT, asm.ABS),
            asm.PLP(),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "berserk vigor bonus")
        add_vigor = space.start_address_snes

        for start, end, name in ((self.MAGICPUNCH_VIGOR_START, self.MAGICPUNCH_VIGOR_END, "fight"),
                                 (self.UMARO_VIGOR_START, self.UMARO_VIGOR_END, "umaro")):
            space = Reserve(start, end, f"berserk vigor bonus {name}", asm.NOP())
            space.write(
                asm.JSL(add_vigor),
            )

    def sniper_chance(self, percent):
        # entered with 8 bit A and X, Y = target; returns carry set (and +50% damage) on success
        if percent >= 100:
            src = [
                asm.INC(self.DAMAGE_MULTIPLIER, asm.DIR),
                asm.SEC(),
                asm.RTL(),
            ]
        else:
            threshold = percent * 256 // 100
            src = [
                asm.PHX(),
                asm.INC(self.RNG_INDEX, asm.DIR),
                asm.LDX(self.RNG_INDEX, asm.DIR),
                asm.LDA(self.RNG_TABLE, asm.LNG_X),
                asm.PLX(),
                asm.CMP(threshold, asm.IMM8),
                asm.BCS("FAIL"),
                asm.INC(self.DAMAGE_MULTIPLIER, asm.DIR),
                asm.SEC(),
                asm.RTL(),

                "FAIL",
                asm.CLC(),
                asm.RTL(),
            ]
        space = Write(Bank.F0, src, "sniper/hawk eye chance")
        roll = space.start_address_snes

        space = Reserve(self.STRONG_VS_FLYING_START, self.STRONG_VS_FLYING_END, "sniper/hawk eye chance", asm.NOP())
        space.write(
            asm.JSL(roll),
            asm.BCC(self.RETURN_BRANCH),
        )

item_buffs = _ItemBuffs()
