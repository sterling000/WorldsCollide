from memory.space import Bank, Reserve, Space, Write
import instruction.asm as asm
import args

class _DesperationAttacks:
    '''Tune desperation attacks (Riot Blade, TigerBreak, X-Meteo, ...).

    The check lives at the top of the Fight command (C2/15C8). A party member's Fight becomes a
    desperation attack only when every one of these holds:

        C2/15CC  battle clock high byte $3a3f >= 3 (768 ticks of the ATB clock at C2/111b, ~25 s)
        C2/15D3  attacker has Near Fatal (hp <= max hp / 8) and not Image or Muddle
        C2/15DE  attacker has neither Zombie nor Clear
        C2/15E5  at least one enemy is targeted ($b9)
        C2/15E9  random byte AND $0f == 0 (1 in 16)
        C2/15F0  character has not used one this battle ($3f2f, cleared at battle start C2/261e)
        C2/15F8  character id < $0b (Gogo is remapped to $0b; Gau, Umaro, guests get none)

    The attack is then cast as spell $f0 + character id through the Magic command path. They are
    all non-physical, so damage is Power*4 + Level*MagPwr*Power/32 (C2/2b69) with defense ignored.

    Strago's SabreSoul ($f7) and Relm's Star Prism ($f8) are the exception: power 0, inflict
    Death, miss when the target is death-protected and are flagged "miss if no status applied"
    (byte 7 bit 0, C2/445c). They therefore do nothing against almost every boss.

    The attacking stat is chosen at C2/2951, shared by every spell-like command:

        C2/2951  LDA $11a2 / LSR         carry = spell is physical
        C2/2955  LDA $3b41,x             magic power
        C2/2958  BCC +                   (8 bytes, C2/2955-295c, replaced by the vigor hook)
        C2/295a  LDA $3b2c,x             vigor * 2 (the physical formula's Vigor2)
        C2/295d  STA $11ae

    The vigor hook keeps that exactly, except a Magic command ($b5 = 2, which is how the Fight
    handler casts a desperation attack at C2/1714) whose attack id ($b6) is a selected desperation
    attack loads Vigor ($3b2c,x / 2) instead, so the magic formula is unchanged apart from the stat.
    Using the physical flag instead would switch to the Fight formula (quadratic in level, far
    weaker before ~level 70) and add the Offering/Genji Glove penalties at C2/2c02.

    Changing the wait (-dpw) also blocks desperation attacks for a character wearing Offering or
    Genji Glove. Both checks run in an F0 routine called from C2/15CC in place of the vanilla
    LDA $3a3f / CMP #$03; the vanilla BCC at C2/15D1 still skips to a normal Fight on carry clear.
    The relic bits are the ones C2/2c02 tests in $3c58 (item data byte 12: Offering $01, Genji
    Glove $10).
    '''

    CHANCE_MASK_ADDR = 0x0215ed     # operand of AND #$0f at C2/15ec
    VANILLA_CHANCE = 16
    WAIT_START = 0x0215cc           # LDA $3a3f / CMP #$03 at C2/15cc, then the vanilla BCC at C2/15d1
    WAIT_END = 0x0215d0
    VANILLA_WAIT = 3
    BATTLE_CLOCK_HIGH = 0x3a3f
    RELIC_EFFECTS = 0x3c58          # indexed by the attacker, which is in Y at C2/15cc
    OFFERING = 0x01
    GENJI_GLOVE = 0x10

    SPELL_DATA_START = 0x046ac0
    SPELL_DATA_SIZE = 14
    SABRE_SOUL = 0xf7
    STAR_PRISM = 0xf8

    # spell data bytes rewritten to match the other (damaging) desperation attacks
    FLAGS1_OFFSET = 2               # vanilla $82 (miss if death protected, abort on allies)
    POWER_OFFSET = 6                # vanilla 0
    FLAGS4_OFFSET = 7               # vanilla $01 (miss if no status applied)
    STATUS1_OFFSET = 10             # vanilla $80 (death)
    DAMAGE_FLAGS1 = 0xa0            # ignore defense, abort on allies (same as the others)

    FIRST_ATTACK_ID = 0xf0          # attack id = $f0 + index into args.commands.DESPERATION_CHARACTERS
    STAT_SELECT_START = 0x022955    # LDA $3b41,x / BCC / LDA $3b2c,x
    STAT_SELECT_END = 0x02295c
    MAGIC_COMMAND = 0x02
    MAGIC_POWER = 0x3b41
    VIGOR2 = 0x3b2c

    def __init__(self):
        if args.desperation_chance is not None and args.desperation_chance != self.VANILLA_CHANCE:
            self.chance(args.desperation_chance)

        if args.desperation_wait is not None and args.desperation_wait != self.VANILLA_WAIT:
            self.wait(args.desperation_wait)

        if args.desperation_strago_relm is not None:
            for spell_id in (self.SABRE_SOUL, self.STAR_PRISM):
                self.make_damaging(spell_id, args.desperation_strago_relm)

        if args.desperation_vigor_characters:
            from args.commands import DESPERATION_CHARACTERS
            attack_ids = [self.FIRST_ATTACK_ID + DESPERATION_CHARACTERS.index(name)
                          for name in args.desperation_vigor_characters]
            self.vigor(attack_ids)

    def vigor(self, attack_ids):
        # entered with carry = physical flag, 8 bit A, X = attacker; must return the stat in A
        src = [
            asm.BCS("PHYSICAL"),
            asm.LDA(0xb5, asm.DIR),             # command
            asm.CMP(self.MAGIC_COMMAND, asm.IMM8),
            asm.BNE("MAGIC"),
            asm.LDA(0xb6, asm.DIR),             # attack id
        ]
        for attack_id in attack_ids:
            src += [
                asm.CMP(attack_id, asm.IMM8),
                asm.BEQ("VIGOR"),
            ]
        src += [
            "MAGIC",
            asm.LDA(self.MAGIC_POWER, asm.ABS_X),
            asm.RTL(),
            "VIGOR",
            asm.LDA(self.VIGOR2, asm.ABS_X),
            asm.LSR(),                          # vigor * 2 -> vigor
            asm.RTL(),
            "PHYSICAL",
            asm.LDA(self.VIGOR2, asm.ABS_X),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "desperation attack vigor stat")
        select_stat = space.start_address_snes

        space = Reserve(self.STAT_SELECT_START, self.STAT_SELECT_END, "desperation attack stat select", asm.NOP())
        space.write(
            asm.JSL(select_stat),
        )
        # falls through to the vanilla STA $11ae at C2/295d

    def chance(self, denominator):
        # denominator is a power of two, so 1 in N is a random byte AND (N - 1) == 0
        space = Reserve(self.CHANCE_MASK_ADDR, self.CHANCE_MASK_ADDR, "desperation attack chance mask")
        space.write(denominator - 1)

    def wait(self, steps):
        # returns carry set when a desperation attack is allowed; 8 bit A, Y = attacker
        # each step is 256 battle clock ticks; CMP #$00 always sets carry
        src = [
            asm.LDA(self.BATTLE_CLOCK_HIGH, asm.ABS),
            asm.CMP(steps, asm.IMM8),
            asm.BCC("RETURN"),                  # too early
            asm.LDA(self.RELIC_EFFECTS, asm.ABS_Y),
            asm.BIT(self.OFFERING | self.GENJI_GLOVE, asm.IMM8),
            asm.BEQ("RETURN"),                  # carry still set from the CMP
            asm.CLC(),                          # wearing Offering or Genji Glove
            "RETURN",
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "desperation attack wait and relic check")
        check = space.start_address_snes

        space = Reserve(self.WAIT_START, self.WAIT_END, "desperation attack battle clock wait", asm.NOP())
        space.write(
            asm.JSL(check),
        )
        # falls through to the vanilla BCC at C2/15d1

    def make_damaging(self, spell_id, power):
        record = self.SPELL_DATA_START + spell_id * self.SPELL_DATA_SIZE
        start = record + self.FLAGS1_OFFSET
        end = record + self.STATUS1_OFFSET

        data = list(Space.rom.get_bytes(start, end - start + 1))
        data[self.FLAGS1_OFFSET - self.FLAGS1_OFFSET] = self.DAMAGE_FLAGS1
        data[self.POWER_OFFSET - self.FLAGS1_OFFSET] = power
        data[self.FLAGS4_OFFSET - self.FLAGS1_OFFSET] = 0x00
        data[self.STATUS1_OFFSET - self.FLAGS1_OFFSET] = 0x00

        space = Reserve(start, end, f"desperation attack {spell_id:#04x} damage")
        space.write(data)

desperation_attacks = _DesperationAttacks()
