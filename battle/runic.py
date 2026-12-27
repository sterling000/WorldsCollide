from memory.space import Bank, Reserve, Write
import instruction.asm as asm
import args

class _Runic:
    '''Make Runic less of a trap: ignore the party's own spells, and keep it up between actions.

    The Runic command (C2/195B) only sets bit $04 of the user's retaliation flags $3e4c,x
    ($02 is a monster's built in runic, e.g. Speck, and $01 is Retort).

    Every attack runs RunicEffect (C2/352B, called from C2/3225) with X = the attacker. If the
    spell has the runic-able flag ($11a3 bit $08) it loops Y over every target and, for each one
    whose $3e4c,y has $04 or $02 set, clears $04 and (if the target can act) adds it to the
    absorbers. Any absorbers turn the attack into an MP restore aimed at themselves. Nothing
    checks who cast the spell or how many targets it had, so a party member's spell, even one
    aimed at every enemy, is pulled onto the Runic user:

        C2/353E  LDA $3e4c,y
        C2/3541  BIT #$06        character runic or monster runic
        C2/3543  BEQ next
        C2/3545  AND #$fb        clear character runic
        C2/3547  STA $3e4c,y

    -runp replaces C2/353E-C2/3542 with a JSL that tests only the monster runic bit ($02)
    when the attacker is a character (X < 8), so party spells skip characters' Runic and leave
    it set. Monster runic still absorbs party spells, as in the original game.

    Runic is otherwise cleared when the user's next action is queued (QueueAction, C2/032B):

        C2/032B  LDA $3e4c,x
        C2/032E  AND #$fa        clear runic and retort
        C2/0330  STA $3e4c,x

    -runk changes that mask to $fe so only Retort is cleared there.

    RunicEffect also clears the bit before it checks that the target can absorb:

        C2/3545  AND #$fb / STA $3e4c,y
        C2/354A  PEA / PEA / JSR CheckStatus     dead, petrified, asleep, stopped, frozen, hidden
        C2/3553  BCC next
        C2/3555  REP #$20 / LDA $3018,y / TSB $ee / SEP #$20     add to absorbers

    In the original game that loss goes unnoticed because Runic ends at the next action anyway.
    Under -runk it would silently strip Runic from a user who is asleep, stopped or KO'd, so
    -runk also moves the clear: C2/3545-C2/3549 become NOPs and C2/3555-C2/355D JSL to a copy
    of the absorber add that clears the bit first. Runic then lasts until it absorbs a spell or
    the battle ends: InitBattle zeroes $3a20-$3ed3, which includes $3e4c.

    -runc N counts enemy spells a character absorbs, in bits 5-6 of their $3e4c,y (bits a character
    never uses; bit 7, a monster's piranha flag, marks a counter pending). The absorber hook at
    C2/3555 (shared with -runk) adds one when the caster is a monster; the absorb that brings the
    count to N resets it, sets bit 7 and records the caster as the absorber's retaliation target
    ($32e0,y = caster / 2 | $80, as C2/362F does). The count lasts for the battle.

    CheckRetal (C2/4C5B) runs after every attack. For a character it only counters physical hits:

        C2/4CB1  CPX #$08 / BCS next      skip monsters
        C2/4CB5  LDA $11a2 / LSR / BCC next   skip unless physical
        C2/4CBB  JSR C2/4CC3              Retort / Interceptor / Black Belt

    Just before it, a monster's pending counter is queued with
        C2/4CA7  LDA #$1f / STA $3a7a     command
        C2/4CAC  JSR C2/4EB2              CreateRetalAction at the retaliation target
        C2/4CAF  BRA next

    -runc replaces C2/4CB1-C2/4CBD with a JSL to an F0 routine, so it adds nothing to C2 (bank C2 has
    no room left with the full seed flag set). For a character with bit 7 set the routine clears it
    and sets the counter the way the Interceptor does: command Magic, attack $f6 (Celes's desperation
    attack Spin Edge); it returns carry and N set, and the BMI goes back to the JSR at C2/4CAC. Otherwise
    it returns carry = physical (N clear) for the vanilla checks, or carry clear for a monster. Spin Edge
    is not in the spell list, so it costs no MP, and it does not use up the once per battle desperation
    flag ($3f2f), which only the Fight command sets.
    '''

    QUEUE_CLEAR_MASK_ADDR = 0x02032f    # operand of AND #$fa at C2/032E
    KEEP_RUNIC_MASK = 0xfe              # clear retort only
    TARGET_CHECK_START = 0x02353e       # LDA $3e4c,y / BIT #$06
    TARGET_CHECK_END = 0x023542
    RETAL_FLAGS = 0x3e4c
    CHARACTER_OR_MONSTER_RUNIC = 0x06
    MONSTER_RUNIC = 0x02
    FIRST_MONSTER_SLOT = 0x08           # slots 0-6 are characters (step 2), 8-18 monsters
    EARLY_CLEAR_START = 0x023545        # AND #$fb / STA $3e4c,y
    EARLY_CLEAR_END = 0x023549
    ADD_ABSORBER_START = 0x023555       # REP #$20 / LDA $3018,y / TSB $ee / SEP #$20
    ADD_ABSORBER_END = 0x02355d
    CLEAR_CHARACTER_RUNIC = 0xfb
    TARGET_MASKS = 0x3018               # 16 bit target mask per slot
    ABSORBERS = 0xee                    # 16 bit absorber mask built by the loop
    COUNTER_METER = 0x60                # bits 5-6 of $3e4c,y: enemy spells absorbed
    COUNTER_METER_STEP = 0x20
    COUNTER_PENDING = 0x80              # bit 7 of $3e4c,y (character slots only)
    RETAL_TARGET = 0x32e0               # last attacker / 2, bit 7 = waiting to retaliate
    CHECK_RETAL_START = 0x024cb1        # CPX #$08 / BCS / LDA $11a2 / LSR / BCC / JSR C2/4CC3
    CHECK_RETAL_END = 0x024cbd
    PHYSICAL_RETAL = 0x4cc3             # Retort / Interceptor / Black Belt checks
    QUEUE_RETAL_BACK = 0xf3             # BMI at C2/4CB7 to the JSR CreateRetalAction (C2/4EB2) at C2/4CAC
    ATTACK_FLAGS = 0x11a2               # bit 0 = physical
    RETAL_COMMAND = 0x3a7a
    RETAL_ATTACK = 0x3a7b
    MAGIC_COMMAND = 0x02
    SPIN_EDGE = 0xf6

    def __init__(self):
        if args.runic_ignore_party:
            self.ignore_party()

        if args.runic_keep:
            self.keep()

        if args.runic_keep or args.runic_counter:
            self.add_absorber()

        if args.runic_counter:
            self.counter()

    def ignore_party(self):
        # entered with 8 bit A and X/Y, X = attacker, Y = target; must return A = $3e4c,y with Z set
        # when the target cannot absorb, for the BEQ at C2/3543 and the AND/STA after it
        src = [
            asm.LDA(self.RETAL_FLAGS, asm.ABS_Y),
            asm.CPX(self.FIRST_MONSTER_SLOT, asm.IMM8),
            asm.BCS("MONSTER_ATTACKER"),
            asm.BIT(self.MONSTER_RUNIC, asm.IMM8),
            asm.RTL(),

            "MONSTER_ATTACKER",
            asm.BIT(self.CHARACTER_OR_MONSTER_RUNIC, asm.IMM8),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "runic ignore party spells")
        check_target = space.start_address_snes

        space = Reserve(self.TARGET_CHECK_START, self.TARGET_CHECK_END, "runic target check", asm.NOP())
        space.write(
            asm.JSL(check_target),
        )
        # falls through to the vanilla BEQ at C2/3543

    def keep(self):
        space = Reserve(self.QUEUE_CLEAR_MASK_ADDR, self.QUEUE_CLEAR_MASK_ADDR, "runic kept between actions")
        space.write(self.KEEP_RUNIC_MASK)

        # the clear moves into the absorber hook, after the status check
        Reserve(self.EARLY_CLEAR_START, self.EARLY_CLEAR_END, "runic early clear", asm.NOP())

    def add_absorber(self):
        # replaces the absorber add at C2/3555, reached only once the target passed the status check;
        # entered with 8 bit A and X/Y, X = attacker, Y = absorber, DP and DB unchanged by the JSL
        src = []
        if args.runic_keep:
            src += [
                asm.LDA(self.RETAL_FLAGS, asm.ABS_Y),
                asm.AND(self.CLEAR_CHARACTER_RUNIC, asm.IMM8),
                asm.STA(self.RETAL_FLAGS, asm.ABS_Y),
            ]
        if args.runic_counter:
            src += [
                asm.CPX(self.FIRST_MONSTER_SLOT, asm.IMM8),
                asm.BCC("ADD_ABSORBER"),            # a party member's spell does not count
                asm.CPY(self.FIRST_MONSTER_SLOT, asm.IMM8),
                asm.BCS("ADD_ABSORBER"),            # monster runic (Speck) has no meter
                asm.LDA(self.RETAL_FLAGS, asm.ABS_Y),
                asm.CLC(),
                asm.ADC(self.COUNTER_METER_STEP, asm.IMM8),
                asm.STA(self.RETAL_FLAGS, asm.ABS_Y),
                asm.AND(self.COUNTER_METER, asm.IMM8),
                asm.CMP(args.runic_counter * self.COUNTER_METER_STEP, asm.IMM8),
                asm.BCC("ADD_ABSORBER"),
                asm.LDA(self.RETAL_FLAGS, asm.ABS_Y),
                asm.AND((~self.COUNTER_METER) & 0xff, asm.IMM8),
                asm.ORA(self.COUNTER_PENDING, asm.IMM8),
                asm.STA(self.RETAL_FLAGS, asm.ABS_Y),
                asm.TXA(),
                asm.SEC(),
                asm.ROR(),                          # caster / 2 with the waiting to retaliate bit
                asm.STA(self.RETAL_TARGET, asm.ABS_Y),
            ]
        src += [
            "ADD_ABSORBER",
            asm.A16(),
            asm.LDA(self.TARGET_MASKS, asm.ABS_Y),
            asm.TSB(self.ABSORBERS, asm.DIR),
            asm.A8(),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "runic add absorber")
        add_absorber = space.start_address_snes

        space = Reserve(self.ADD_ABSORBER_START, self.ADD_ABSORBER_END, "runic add absorber", asm.NOP())
        space.write(
            asm.JSL(add_absorber),
        )
        # falls through to the next loop iteration at C2/355E

    def counter(self):
        # far routine in F0, called from CheckRetal with 8 bit A and X, X = target being checked, DB unchanged;
        # returns carry clear to skip, carry set + N clear for the physical checks, carry set + N set to queue
        src = [
            asm.CPX(self.FIRST_MONSTER_SLOT, asm.IMM8),
            asm.BCS("NO_RETAL"),
            asm.LDA(self.RETAL_FLAGS, asm.ABS_X),
            asm.BPL("PHYSICAL_CHECK"),
            asm.AND((~self.COUNTER_PENDING) & 0xff, asm.IMM8),
            asm.STA(self.RETAL_FLAGS, asm.ABS_X),
            asm.LDA(self.MAGIC_COMMAND, asm.IMM8),
            asm.STA(self.RETAL_COMMAND, asm.ABS),
            asm.LDA(self.SPIN_EDGE, asm.IMM8),       # N set: $f6 is negative
            asm.STA(self.RETAL_ATTACK, asm.ABS),
            asm.SEC(),
            asm.RTL(),

            "NO_RETAL",
            asm.CLC(),
            asm.RTL(),

            "PHYSICAL_CHECK",
            asm.LDA(self.ATTACK_FLAGS, asm.ABS),
            asm.LSR(),                              # carry = physical, N clear
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "runic counter check")
        counter_check = space.start_address_snes

        space = Reserve(self.CHECK_RETAL_START, self.CHECK_RETAL_END, "runic counter retaliation", asm.NOP())
        space.write(
            asm.JSL(counter_check),
            asm.BCC("NEXT_TARGET"),
            asm.BMI(self.QUEUE_RETAL_BACK),
            asm.JSR(self.PHYSICAL_RETAL, asm.ABS),
            asm.NOP(), asm.NOP(),
            "NEXT_TARGET",
        )
        # NEXT_TARGET is C2/4CBE, the loop's DEX / DEX

runic = _Runic()
