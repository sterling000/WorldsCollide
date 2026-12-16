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

    def __init__(self):
        if args.runic_ignore_party:
            self.ignore_party()

        if args.runic_keep:
            self.keep()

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

        # only clear runic once the target passed the status check and really absorbs;
        # entered with 8 bit A and X/Y, Y = target, DP and DB unchanged by the JSL
        src = [
            asm.LDA(self.RETAL_FLAGS, asm.ABS_Y),
            asm.AND(self.CLEAR_CHARACTER_RUNIC, asm.IMM8),
            asm.STA(self.RETAL_FLAGS, asm.ABS_Y),
            asm.A16(),
            asm.LDA(self.TARGET_MASKS, asm.ABS_Y),
            asm.TSB(self.ABSORBERS, asm.DIR),
            asm.A8(),
            asm.RTL(),
        ]
        space = Write(Bank.F0, src, "runic clear on absorb")
        add_absorber = space.start_address_snes

        space = Reserve(self.EARLY_CLEAR_START, self.EARLY_CLEAR_END, "runic early clear", asm.NOP())
        space = Reserve(self.ADD_ABSORBER_START, self.ADD_ABSORBER_END, "runic add absorber", asm.NOP())
        space.write(
            asm.JSL(add_absorber),
        )
        # falls through to the next loop iteration at C2/355E

runic = _Runic()
