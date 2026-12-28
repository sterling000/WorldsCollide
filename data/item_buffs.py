'''Item, spell and esper buffs (-rrb, -bio, -gmc, -wbp, -esp). The battle code for -bzv and -snp is in battle/item_buffs.py.

Item data is 30 bytes per item at D8/5000 (Item.DATA_START_ADDR). The bytes used here:
    20  battle power (weapons, tools) / defense
    25  status 2 set while equipped (CalcEquipEffect, C2/0F9A, ORs it into $11bc for relics and armor),
        read as Item.relic_equip_cond_byte; Item.write writes it back, so it is set on the Item object
    27  weapon special effect (high nibble) / block animation (low nibble); 7 = use MP for a critical hit
        (C2/3F22, as on Ragnarok, Illumina, Rune Edge and Punisher)
Item.write rewrites only bytes 1-4, 19, 25 and 28-29, so bytes 20 and 27 are written to the ROM directly.

Ability data is 14 bytes per attack at C4/6AC0, power at byte 6. The Spells, Magiteks and Espers objects rewrite their
whole entries, so those powers are set on the objects. The Tools Bio Blaster is attack $7d (ThrowToolsOffsetTbl in InitTarget),
which no object writes back.
'''
from data.ability_data import AbilityData
from data.item import Item
from data.item_names import name_id as item_id
from data.spell_names import name_id as spell_id

BERSERK = 0x10                      # status 2 bit

WEAPON_SPECIAL_OFFSET = 27
MP_CRIT_SPECIAL = 0x70
BATTLE_POWER_OFFSET = 20

BATTLE_POWERS = {
    "Excalibur"     : 255,          # vanilla 217
    "Sky Render"    : 255,          # vanilla 215
    "Dragon Claw"   : 215,          # vanilla 188
    "Tiger Fangs"   : 255,          # vanilla 215
    "AutoCrossbow"  : 150,          # vanilla 125
}

ABILITY_DATA_START = 0x046ac0
ABILITY_POWER_OFFSET = 6
BIO_POWER = 75                      # vanilla 53, also used by monsters that cast Bio
TOOLS_BIO_BLASTER = 0x7d
TOOLS_BIO_BLASTER_POWER = 60        # vanilla 20
MAGITEK_BIO_BLAST = 3               # magitek index (attack $86)
MAGITEK_BIO_BLAST_POWER = 90        # vanilla 60

ESPER_POWER = 100
ESPER_SUMMONS = {                   # esper index (attack = $36 + index): summon name, vanilla power
    0 : "Bolt Fist",                # Ramuh, 50
    1 : "Inferno",                  # Ifrit, 51
    2 : "Gem Dust",                 # Shiva, 52
    4 : "Earth Aura",               # Terrato, 93
    6 : "Chaos Wing",               # Maduin, 55
    7 : "Sea Song",                 # Bismark, 58
}

def _item_address(name, offset):
    return Item.DATA_START_ADDR + item_id[name] * Item.DATA_SIZE + offset

def rage_ring_berserk(items):
    items.items[item_id["Rage Ring"]].relic_equip_cond_byte |= BERSERK

def graedus_mp_crit(rom):
    address = _item_address("Graedus", WEAPON_SPECIAL_OFFSET)
    rom.set_byte(address, (rom.get_byte(address) & 0x0f) | MP_CRIT_SPECIAL)

def weapon_battle_powers(rom):
    for name, power in BATTLE_POWERS.items():
        rom.set_byte(_item_address(name, BATTLE_POWER_OFFSET), power)

def bio(rom, spells, magiteks):
    spells.spells[spell_id["Bio"]].power = BIO_POWER
    magiteks.magiteks[MAGITEK_BIO_BLAST].power = MAGITEK_BIO_BLAST_POWER
    address = ABILITY_DATA_START + TOOLS_BIO_BLASTER * AbilityData.DATA_SIZE + ABILITY_POWER_OFFSET
    rom.set_byte(address, TOOLS_BIO_BLASTER_POWER)

def esper_powers(espers):
    for esper_index in ESPER_SUMMONS:
        espers.espers[esper_index].power = ESPER_POWER

def mod(data):
    args = data.args
    if args.rage_ring_berserk:
        rage_ring_berserk(data.items)
    if args.graedus_mp_crit:
        graedus_mp_crit(data.rom)
    if args.weapon_battle_power_buffs:
        weapon_battle_powers(data.rom)
    if args.bio_buffs:
        bio(data.rom, data.spells, data.magiteks)
    if args.esper_power_buffs:
        esper_powers(data.espers)
