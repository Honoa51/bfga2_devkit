"""
Battlefleet Gothic Armada 2 modkit module.

Decrypts (requires associated bfga2_crypto module) and parses game CSV and localization files.
Builds lookup indexes, and resolves relationships between
weapon statistics, armament schemas, battery schemas, and ship statistics.
"""

from bfga2_paths import get_path
from bfga2_loc import LocalizationDocument, XmlEntry

from pathlib import Path
import csv
import io
import bfga2_crypto

# =================================================
# Static References
# =================================================
_LANG_FILE_PREFIX = "Lang"

_LANG_TO_FILE_CODE: dict[str, str] = {
    "en": "EN",
    "fr": "FR",
    "ru": "RU",
    "es": "ES",
    "de": "DE",
    "zh-Hans": "CHN"
}

_FILE_CODE_TO_LANG: dict[str, str] = {
    file_code: lang for lang, file_code in _LANG_TO_FILE_CODE.items()
}

_XML_HEADER = '<?xml version="1.0" encoding="UTF-8"?>\r\n'
_XML_ROOT_OPEN_PREFIX = '<root short_language="'
_XML_ROOT_OPEN_SUFFIX = '">\r\n'
_XML_ENTRY_INDENT = "   "
_XML_ENTRY_SEP = f">\r\n{_XML_ENTRY_INDENT}<"
_XML_ROOT_CLOSE = '\r\n</root>'

# Dev-notes
# Ship: LocaNameKey
# _{line}_{variation}
# _00_01: Type eg (Weapon, Weapon Skill, Upgrade, etc.)
# _01_01: Name
# _02_01: Stats
# _03_01: Range or Special Cooldown
# And so on, second types like Melta Torpedoes from Normal Torpedoes is on _04_01

# ==================================================
# Helper Functions
# ==================================================

def _parse_tag_chunk(chunk: str) -> tuple[str, str]:
    """Extract the tag and text from a stripped localization entry."""
    for i in range(0, (len(chunk) - 3) // 2 + 1):
        tag_candidate = chunk[:i]
        if chunk.startswith(tag_candidate + ">") and chunk.endswith("</" + tag_candidate):
            text = chunk.removeprefix(tag_candidate + ">").removesuffix("</" + tag_candidate)
            return tag_candidate, text
    raise ValueError(f"Could not find matching tag and delimiters in {chunk!r}")

def _parse_chunk(chunk: str) -> tuple[str | None, str]:
    """Parse a single stripped localization entry. Returns (tag, text) for a standard entry, or (None, text) for an XML comment."""
    if chunk.startswith("!--") and chunk.endswith("--"):
        return None, chunk.removeprefix("!--").removesuffix("--")
    return _parse_tag_chunk(chunk)

def _parse_csv(text: str) -> list[dict[str, str]]:
    """Parse csv text into a list of row dictionaries"""
    return list(csv.DictReader(io.StringIO(text)))

def _build_index(entries: list[dict], key: str) -> dict[str, list[dict]]:
    """Group a list of dictionaries by key, preserving duplicates and order."""
    index = {}
    for entry in entries:
        index.setdefault(entry[key], []).append(entry)
    return index

def _get_index_entry(index: dict, key, field: str | None = None, pos: int = 0):
    """Retrieve an entry from an index built by _build_index()."""
    entries = index.get(key)
    if not entries:
        return None
    entry = entries[pos]
    return entry[field] if field else entry

def _clean_bp_path(raw_type: str) -> str:
    raw_type = raw_type.strip()
    if raw_type.startswith("BlueprintGeneratedClass'") and raw_type.endswith("'"):
        return raw_type[len("BlueprintGeneratedClass'"):-1]
    return raw_type

def _short_bp_name(bp_path: str) -> str:
    return _clean_bp_path(bp_path).rsplit("/", 1)[-1].split(".", 1)[0]

def _validate_lang(lang: str) -> None:
    if lang not in _LANG_TO_FILE_CODE:
        valid = ", ".join(sorted(_LANG_TO_FILE_CODE))
        raise ValueError(f"Unsupported language {lang!r}. Expected one of: {valid}")

def get_lang_xml_stem(lang: str) -> str:
    _validate_lang(lang)
    return f"{_LANG_FILE_PREFIX}{_LANG_TO_FILE_CODE[lang]}.xml"

def get_lang_xml_code(filepath: str | Path) -> str:
    stem = Path(filepath).stem # e.g.,  "LangCHN.xml" -> "LangCHN"
    if not stem.startswith(_LANG_FILE_PREFIX):
        raise ValueError(f"Expected filename starting with {_LANG_FILE_PREFIX}, got {Path(filepath).name!r}")
    file_code = stem.removeprefix(_LANG_FILE_PREFIX)
    if file_code not in _FILE_CODE_TO_LANG:
        valid = ", ".join(sorted(_FILE_CODE_TO_LANG))
        raise ValueError(f"Unsupported file language code {file_code!r}. Expected one of: {valid}")
    return _FILE_CODE_TO_LANG[file_code]

# ======================================
# Public Parsers and File Loaders
# ======================================

def parse_bfga2_xml(xml_text: str) -> tuple[str, list[dict]]:
    """
    Parse BFGA2 localization xml into an ordered list of entries.

    Each entry is represented by a dictionary containing:
        index: Position of the entry in the original localization file.
        tag: Localization key, or None for an XML comment.
        text: Text content of the entry.
        
    Preserves entry order and duplicate localization keys
    """
    if _XML_ROOT_OPEN_PREFIX not in xml_text:
        raise ValueError(f"Missing {_XML_ROOT_OPEN_PREFIX}...\"> tag in XML")

    after_prefix = xml_text.split(_XML_ROOT_OPEN_PREFIX, 1)[1]

    lang, rest = after_prefix.split(_XML_ROOT_OPEN_SUFFIX,1)
    _validate_lang(lang)

    body = rest.rsplit(_XML_ROOT_CLOSE, 1)[0]
    chunks = body.strip().removeprefix("<").removesuffix(">").split(_XML_ENTRY_SEP)

    entries = []

    for idx, chunk in enumerate(chunks):
        tag, text = _parse_chunk(chunk)
        entries.append({"index": idx, "tag": tag, "text": text})

    return lang, entries

def serialize_bfga2_xml(entries: list[dict], lang: str = "en") -> str:
    _validate_lang(lang)

    chunks = []

    for entry in entries:
        tag = entry["tag"]
        text = entry["text"]
        if tag is None:
            chunks.append(f"<!--{text}-->")
        else:
            chunks.append(f"<{tag}>{text}</{tag}>")

    body = _XML_ENTRY_SEP.join(
        chunk.removeprefix("<").removesuffix(">") for chunk in chunks
    )
    return (
        f'{_XML_HEADER}'
        f'{_XML_ROOT_OPEN_PREFIX}{lang}{_XML_ROOT_OPEN_SUFFIX}'
        f'{_XML_ENTRY_INDENT}<{body}>'
        f'{_XML_ROOT_CLOSE}'
    )

def load_bfga2_csv(csv_file) -> list[dict]:
    """Decrypt and parse a BFGA2 csv file into a list or row dictionaries"""
    text = bfga2_crypto.read_bfga2_text_file(csv_file)
    return _parse_csv(text)

def load_bfga2_xml(xml_file) -> tuple[str, list[dict]]:
    """Decrypt and parse a BFGA2 localization xml file."""
    text = bfga2_crypto.read_bfga2_text_file(xml_file)
    return parse_bfga2_xml(text)

# ==================================================
# Catalog Builder Functions
# ==================================================

def build_weapon_catalog(weapon_stats: list[dict], loc_index: dict) -> dict:
    """
    Build a weapon catalog indexed by weapon stat identifier.

    Associates each weapon statistics record with its localized display name.
    Localization keys are derived from the statistics identifier by appending
    '_01_01'.

    Each catalog entry contains:
        name: Localized display name, or None if unavailable.
        stats: Original weapon stats record.
    """
    catalog = {}
    for weapon in weapon_stats:
        stat_id = weapon["..."]
        name = _get_index_entry(loc_index, f"{stat_id}_01_01", "text")
        catalog[stat_id] = {
            "name": name,
            "stats": weapon
        }
    return catalog

def build_armament_catalog(armament_schema: list[dict], weapon_catalog: dict) -> dict:
    """
    Build an armament catalog indexed by armament schema identifier.

    Resolves each armament's IdBodyPartStats reference against the weapon
    catalog, associating the armament with its weapon name and statistics.

    Each catalog entry contains:
        name: Associated weapon display name, or None if unresolved.
        stats: Associated weapon statistics record, or None if unresolved.
    """
    catalog = {}
    for armament in armament_schema:
        arm_id = armament["---"]
        stat_id = armament.get("IdBodyPartStats")
        weapon_entry = weapon_catalog.get(stat_id)
        if weapon_entry:
            name = weapon_entry.get("name")
            stats = weapon_entry.get("stats")
        else:
            name = None
            stats = None
        catalog[arm_id] = {
            "name": name,
            "stats": stats
        }
            
    return catalog

def build_battery_catalog(battery_schema: list[dict], armament_catalog: dict) -> dict:
    """
    Build a battery catalog indexed by battery schema identifier.

    Resolves the MacroArmamentSchema and LanceArmamentSchema references
    against the armament catalog.

    Each battery entry contains:
        Macro: Associated armament catalog entry, or None.
        Lance: Associated armament catalog entry, or None.
    """
    armament_types = (
        ("MacroArmamentSchema", "Macro"),
        ("LanceArmamentSchema", "Lance"),
    )
    catalog = {}
    for battery in battery_schema:
        bat_id = battery["---"]
        catalog[bat_id] = {
            arm_type: armament_catalog.get(battery[schema_col]) if battery.get(schema_col) else None
            for schema_col, arm_type in armament_types                  
        }
    return catalog

# ==================================================
# Master Weapons Catalog Function
# ==================================================

def build_weapon_catalogs(weapon_stats: list[dict], armament_schema: list[dict], battery_schema: list[dict], loc_index: dict) -> dict:
    """
    Build the interconnected weapon, armament, and battery catalogs in dependency order:
        1. Weapon statistics and localized names.
        2. Armaments referencing weapon statistics.
        3. Batteries referencing armaments.

    Returns a dictionary keyed by 'weapons', 'armaments', and 'batteries'.
    """
    weapon_catalog = build_weapon_catalog(weapon_stats, loc_index)
    armament_catalog = build_armament_catalog(armament_schema, weapon_catalog)
    battery_catalog = build_battery_catalog(battery_schema, armament_catalog)

    catalogs = {
        "weapons": weapon_catalog,
        "armaments": armament_catalog,
        "batteries": battery_catalog
    }
    return catalogs

def build_ship_catalog(ship_stats: list[dict], loc_index: dict) -> dict:
    """
    Build a ship catalog indexed by ship statistics identifier.

    Associates each ship statistics record with its localized display name,
    using the record's LocaNameKey as its localization reference.

    Each catalog entry contains:
        name: Localized display name, or None if unavailable.
        stats: Original ship statistics record.
    """
    catalog = {}
    for ship in ship_stats:
        ship_id = ship["..."]
        name = _get_index_entry(loc_index, ship["LocaNameKey"], "text")
        catalog[ship_id] = {
            "name": name,
            "stats": ship
        }
    return catalog

# ==================================================
# Loader Functions
# ==================================================

def load_localization_index() -> dict[str, list[dict]]:
    """Load and index the active localization xml file"""
    entries = load_bfga2_xml(get_path("langEN.xml"))[1]
    return _build_index(entries, "tag")

def load_weapon_catalogs() -> dict:
    """
    Load the configured weapon-related game data and build its catalogs.

    Loads English localization, weapon statistics, armament schemas, and
    battery schemas. Builds a localization index and passes the parsed
    data to build_weapon_catalogs().

    Returns a dictionary containing 'weapons', 'armaments', and 'batteries'.
    """
    loc_index = load_localization_index()

    weapon_stats = load_bfga2_csv(get_path("ArmamentStatsOfficial.csv"))
    armament_schema = load_bfga2_csv(get_path("ArmamentSchemaOfficial.csv"))
    battery_schema = load_bfga2_csv(get_path("BatterySchemaOfficial.csv"))

    return build_weapon_catalogs(weapon_stats, armament_schema, battery_schema, loc_index)

def load_ship_catalog() -> dict:
    """
    Load the configured ship statistics and localization data and build
    the ship catalog.

    Returns a dictionary indexed by ship statistics identifier.
    """
    loc_index = load_localization_index()

    ship_stats = load_bfga2_csv(get_path("UnitStatsOfficial.csv"))

    return build_ship_catalog(ship_stats, loc_index)

def load_catalogs() -> dict:
    """Load and build all weapon, armament, battery, and ship catalogs."""
    loc_index = load_localization_index()
    weapons = load_weapon_catalogs()
    ships = load_ship_catalog()

    return {
        **weapons,
        "ships": ships,
        "localization": loc_index
    }

# Registry Files
# Link from ArmamentStats.csv ids as a root to the appropriate bodypartclass, type, and schema id. 

def build_armament_registry(
    stats: list[dict[str, str]],
    armaments: list[dict[str, str]],
) -> dict[str, list[dict[str, str]]]:
    """Map each ArmamentStats ID to its matching ArmamentSchema entries."""
    registry: dict[str, list[dict[str, str]]] = {
        stat["..."].strip(): [] for stat in stats if stat.get("...")
    }
    seen: set[tuple[str, str, str]] = set()

    for row in armaments:
        stat_id = row.get("IdBodyPartStats", "").strip()
        if stat_id not in registry:
            continue

        schema_id = row.get("---", "").strip()
        raw_type = row.get("Type", "").strip()
        bodypartclass = _clean_bp_path(raw_type)

        dedup_key = (stat_id, schema_id, bodypartclass)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        registry[stat_id].append({
            "armament_schema": schema_id,
            "bodypartclass": bodypartclass,
            "nickname": _short_bp_name(raw_type),
        })

    return registry

def build_weapon_registry(
    stats: list[dict[str, str]],
    armaments: list[dict[str, str]],
    batteries: list[dict[str, str]],
) -> dict[str, list[dict[str, object]]]:
    """Map each ArmamentStats ID to ArmamentSchema entries and their BatterySchema mounts."""
    # 1. Index BatterySchema rows by the ArmamentSchema IDs they reference
    arm_to_batteries: dict[str, list[dict[str, str]]] = defaultdict(list)
    rank_cols = (
        ("Macro", "MacroArmamentSchema"),
        ("Lance", "LanceArmamentSchema"),
    )

    for row in batteries:
        bat_id = row.get("---", "").strip()
        raw_type = row.get("Type", "").strip()
        bp_class = _clean_bp_path(raw_type)
        nickname = _short_bp_name(raw_type)

        for rank, col in rank_cols:
            arm_id = row.get(col, "").strip()
            if arm_id:
                arm_to_batteries[arm_id].append({
                    "battery_schema": bat_id,
                    "rank": rank,
                    "bodypartclass": bp_class,
                    "nickname": nickname,
                })

    # 2. Build the ArmamentStats -> ArmamentSchema -> BatterySchema registry
    registry: dict[str, list[dict[str, object]]] = {
        stat["..."].strip(): [] for stat in stats if stat.get("...")
    }
    seen: set[tuple[str, str, str]] = set()

    for row in armaments:
        stat_id = row.get("IdBodyPartStats", "").strip()
        if stat_id not in registry:
            continue

        schema_id = row.get("---", "").strip()
        raw_type = row.get("Type", "").strip()
        bodypartclass = _clean_bp_path(raw_type)

        dedup_key = (stat_id, schema_id, bodypartclass)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        registry[stat_id].append({
            "armament_schema": schema_id,
            "bodypartclass": bodypartclass,
            "nickname": _short_bp_name(raw_type),
            "batteries": list(arm_to_batteries.get(schema_id, [])),
        })

    return registry

import json

def export_profiles(file_name: str, profile: dict) -> None:
    with open(file_name, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, default=lambda o: sorted(o) if isinstance(o, set) else o)

def load_ships():
    text = bfga2_crypto.read_bfga2_text_file(get_path("UnitSchemaOfficial.json"))
    start = text.find("[")
    last_comma = text.rfind(",")

    if start == -1 or last_comma == -1 or last_comma < start:
        raise ValueError("Could not locate schema json file or trailing comma.")
    units_text = text[start:last_comma] + "]"
    return json.loads(units_text)

from collections import defaultdict

def audit_ship_bodyparts(
    ships: list[dict],
    armaments: list[dict[str, str]],
    batteries: list[dict[str, str]],
) -> dict[str, list[dict[str, str]]]:
    """Compare all ship socket bodypartclass values against ArmamentSchema and BatterySchema."""
    schema_bps: dict[str, set[str]] = defaultdict(set)
    for row in armaments + batteries:
        schema_id = row.get("---", "").strip()
        bp_class = _clean_bp_path(row.get("Type", ""))
        if schema_id and bp_class:
            schema_bps[schema_id].add(bp_class)

    report: dict[str, list[dict[str, str]]] = {
        "exact_match": [],
        "bp_override": [],
        "missing_schema": [],
    }

    for ship in ships:
        ship_name = ship.get("unitname")
        for rec in ship.get("schema", []):
            bp_data = rec.get("bp_schema_data", {})
            id_schema = bp_data.get("idSchema", "").strip()
            if not id_schema:
                continue

            ship_bp = bp_data.get("bodypartclass", "").strip()
            entry = {
                "ship": ship_name,
                "socket": rec.get("socket", ""),
                "partType": bp_data.get("partType", ""),
                "idSchema": id_schema,
                "ship_bp": _short_bp_name(ship_bp),
                "csv_bps": ", ".join(sorted(_short_bp_name(p) for p in schema_bps.get(id_schema, set()))),
            }

            if id_schema not in schema_bps:
                report["missing_schema"].append(entry)
            elif ship_bp in schema_bps[id_schema]:
                report["exact_match"].append(entry)
            else:
                report["bp_override"].append(entry)

    return report

def build_bp_path_tree(
    ships: list[dict],
    armaments: list[dict[str, str]],
    batteries: list[dict[str, str]],
) -> dict:
    """Group observed idSchemas under a folder tree split from bodypartclass paths."""
    tree: dict = {}

    def insert(raw_bp: str, part_type: str, id_schema: str) -> None:
        bp_path = _clean_bp_path(raw_bp)
        if not bp_path:
            return

        parts = bp_path.lstrip("/").split("/")

        node = tree
        for folder in parts[:-1]:
            node = node.setdefault(folder, {})

        leaf = node.setdefault(
            parts[-1],
            {"part_types": set(), "id_schemas": set(), "full_path": bp_path},
        )
        if part_type:
            leaf["part_types"].add(part_type)
        if id_schema:
            leaf["id_schemas"].add(id_schema)

    for ship in ships:
        for rec in ship.get("schema", []):
            bp_data = rec.get("bp_schema_data", {})
            insert(
                bp_data.get("bodypartclass", ""),
                bp_data.get("partType", "").strip(),
                bp_data.get("idSchema", "").strip(),
            )

    for row in armaments:
        insert(row.get("Type", ""), "ARMAMENT", row.get("---", "").strip())

    for row in batteries:
        insert(row.get("Type", ""), "BATTERY", row.get("---", "").strip())

    return tree

def map_schema_to_bodyparts(
    ships: list[dict],
    armaments: list[dict[str, str]],
    batteries: list[dict[str, str]],
) -> dict[str, list[str]]:
    """Map every idSchema to all full bodypartclass paths linked to it."""
    schema_to_bps: dict[str, set[str]] = defaultdict(set)

    def add(id_schema: str, raw_bp: str) -> None:
        id_schema = id_schema.strip()
        bp_path = _clean_bp_path(raw_bp)
        if id_schema and bp_path:
            schema_to_bps[id_schema].add(bp_path)

    # 1. Collect from all ship schemas
    for ship in ships:
        for rec in ship.get("schema", []):
            bp_data = rec.get("bp_schema_data", {})
            add(bp_data.get("idSchema", ""), bp_data.get("bodypartclass", ""))

    # 2. Collect from ArmamentSchema and BatterySchema CSVs
    for row in armaments:
        add(row.get("---", ""), row.get("Type", ""))

    for row in batteries:
        add(row.get("---", ""), row.get("Type", ""))

    return {
        schema_id: sorted(bps)
        for schema_id, bps in sorted(schema_to_bps.items())
    }

def main():
    units = load_ships()

    units_index = _build_index(units, "unitname")

    stats = load_bfga2_csv(get_path("ArmamentStatsOfficial.csv"))
    armaments = load_bfga2_csv(get_path("ArmamentSchemaOfficial.csv"))
    batteries = load_bfga2_csv(get_path("BatterySchemaOfficial.csv"))

    audit = audit_ship_bodyparts(units, armaments, batteries)

    export_profiles("schema_audit.json", audit)

    tree_diagram = build_bp_path_tree(units, armaments, batteries)

    export_profiles("bodypart_tree.json", tree_diagram)

    tree_diagram_2 = map_schema_to_bodyparts(units, armaments, batteries)

    export_profiles("weapon_id_tree.json", tree_diagram_2)

    # registry = build_weapon_registry(stats, armaments, batteries)

    # export_profiles("vanilla_weapons.json", registry)



    # stats_index = _build_index(stats, "...")
    # arm_index = _build_index(armaments, "IdBodyPartStats")

    # for idx, armament in arm_index.items():
    #     print(f"{idx}: {len(armament)}")


if __name__ == "__main__":
    main()