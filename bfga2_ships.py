"""
Battlefleet Gothic Armada 2 modkit module.

Parses UnitSchema JSON data and builds ship prototypes and assemblies.
"""
from dataclasses import dataclass, field
import json
from itertools import count
# =============================
# Constants
# =============================

_CRLF = "\r\n"

_PLACEHOLDER = {
    "unitname": "",
    "unitClass": "None",
    "faction": "NONE",
    "tonnage": "ESCORT",
    "legit": "OFFICIAL",
    "schema": [],
    "effects": [],
    "miniature": "None"
}

_WEAPON_ARCS: dict[str, tuple[str, int]] = {
    "Weapon_Angle_Side_Front": ("Forward", 10),
    "Weapon_Angle_Side_Front_90": ("Forward", 90),
    "Weapon_Angle_Side_Front_270": ("Forward", 270),
    "Weapon_Angle_Side_SideFront_180": ("Forward", 180),
    "Weapon_Angle_Side_Side_90": ("Side", 90),
    "Weapon_Angle_Side_LeftRightSide_90": ("Side", 180),
    "Weapon_Angle_Side_360": ("Forward", 360),
}

# =============================
# Ship Objects
# =============================

@dataclass
class SchemaComponent:
    id_schema: str
    bodypartclass: str
    part_type: str = "BODYPART"
    sockets: dict[str, SchemaSocket] = field(default_factory=dict)

@dataclass
class SchemaSocket:
    name: str
    mounted: SchemaComponent | None = None
    
@dataclass
class ShipSchema:
    base_hull: SchemaComponent
    unitname: str = ""
    unitClass: str = "None"
    faction: str = "NONE"
    tonnage: str = "ESCORT"    
    effects: list = field(default_factory=list)
    miniature: str = "None"

# Todo: 
# Add support for ship display name
# Add support for socket firing arc
# Add support for prototype component reference

# =============================
# Private Helper Functions
# =============================

def _build_hull_tree(schema_rows: list[dict]) -> SchemaComponent:
    if not schema_rows:
        raise ValueError("Ship has an empty schema.")

    nodes: dict[int, SchemaComponent] = {}
    root: SchemaComponent | None = None

    for row in schema_rows:
        node_id: int = row["id"]
        parent_id: int = row["idparent"]
        if node_id in nodes:
            raise ValueError(f"Duplicate schema node id {node_id}")

        bp = row["bp_schema_data"]
        comp = SchemaComponent(
            id_schema=bp.get("idSchema", ""),
            bodypartclass=bp.get("bodypartclass", "None"),
            part_type=bp.get("partType", "")
        )
        nodes[node_id] = comp

        if parent_id == -1:
            if root is not None:
                raise ValueError("Multiple root hull nodes (idparent == -1) found.")
            root = comp
        else:
            if parent_id not in nodes:
                raise KeyError(f"Broken or out of order parent link: idparent {parent_id}.")
            socket_name: str = row["socket"]
            parent = nodes[parent_id]
            if socket_name in parent.sockets:
                raise ValueError(f"Duplicate socket {socket_name!r} on parent id {parent_id}.")
            parent.sockets[socket_name] = SchemaSocket(name=socket_name, mounted=comp)
    if root is None:
        raise ValueError("No root hull node (idparent == -1) found in ship schema.")
    return root        

def _flatten_hull_tree(hull: SchemaComponent) -> list[dict]:
    """Flatten a Component/Socket tree into schema rows with sequential id and idparent links."""
    schema_rows: list[dict] = []
    next_id = count(0)

    def flatten_tree_by_id(comp: SchemaComponent, parent_id: int, socket_name: str) -> None:
        my_id = next(next_id)
        schema_rows.append({
            "idparent": parent_id,
            "id": my_id,
            "socket": socket_name,
            "bp_schema_data": {
                "idSchema": comp.id_schema,
                "bodypartclass": comp.bodypartclass,
                "partType": comp.part_type,
                "legit": _PLACEHOLDER["legit"]
            }
        })
        for sock in comp.sockets.values():
            if sock.mounted is not None:
                flatten_tree_by_id(sock.mounted, my_id, sock.name)

    flatten_tree_by_id(hull, parent_id=-1, socket_name="None")
    return schema_rows

# =============================
# Core Functions
# =============================

def extract_bfga2_units(raw_text: str) -> list[dict]:
    start = raw_text.find("[")
    last_comma = raw_text.rfind(",")
    if start == -1 or last_comma == -1 or last_comma < start:
        raise ValueError("Could not locate unit schema json array or trailing comma.")
    raw_entries = json.loads(raw_text[start:last_comma] + "]")
    trimmed_entries = [entry for entry in raw_entries if entry.get("unitname") and entry.get("schema")]
    return trimmed_entries

def compile_bfga2_units(ships: list[ShipSchema]) -> str:
    unit_dicts = [
        _PLACEHOLDER,
        *(serialize_ship(ship) for ship in ships)
    ]
    formatted_units = [
        "\t\t" + json.dumps(unit, indent="\t").replace("\n", f"{_CRLF}\t\t")
        for unit in unit_dicts
    ]

    inner_body = f",{_CRLF}".join(formatted_units)

    return _CRLF.join((
        "{",
        '\t"units: [',
        f"{inner_body},",
        "\t]",
        "}"
    ))

def parse_ship(raw_ship: dict) -> ShipSchema:
    """Convert the raw ship entry into a mutable Ship structure"""
    merged = {**_PLACEHOLDER, **raw_ship}
    return ShipSchema(
        # base_hull=nodes[root_id],
        base_hull=_build_hull_tree(merged["schema"]),
        unitname=merged["unitname"],
        unitClass=merged["unitClass"],
        faction=merged["faction"],
        tonnage=merged["tonnage"],   
        effects=list(merged["effects"]),
        miniature=merged["miniature"],
    )

def serialize_ship(ship: ShipSchema) -> dict:
    """Serialize a mutable Ship structure back into a raw ship dictionary."""
    return{
        "unitname": ship.unitname,
        "unitClass": ship.unitClass,
        "faction": ship.faction,
        "tonnage": ship.tonnage,
        "legit": _PLACEHOLDER["legit"],
        "schema": _flatten_hull_tree(ship.base_hull),
        "effects": list(ship.effects),
        "miniature": ship.miniature
    }

# =============================
# Convenience Functions
# =============================

def parse_ships(raw_ships: list[dict]) -> list[ShipSchema]:
    return [parse_ship(raw) for raw in raw_ships]

def resolve_socket(ship: ShipSchema, *socket_path: str) -> SchemaSocket:
    """Walk from ship.base_hull through mounted components to a target Socket."""
    # Usage:
    #   deck_sock = resolve_socket(ship, "Deck")
    #   nova_sock = resolve_socket(ship, "Prow", "NovaArtillery")
    #   nova_sock.mounted = new_nova_component
    if not socket_path:
        raise ValueError("Must provide at least one socket name.")

    current = ship.base_hull
    socket: SchemaSocket | None = None

    for depth, socket_name in enumerate(socket_path):
        if socket_name not in current.sockets:
            raise KeyError(f"Socket {socket_name!r} not found at path {socket_path[:depth+1]}")
        socket = current.sockets[socket_name]

        if depth < len(socket_path) -1:
            if socket.mounted is None:
                raise ValueError(f"Cannot traverse past unmounted socket {socket_name!r}")
            current = socket.mounted
    assert socket is not None
    return socket

from collections.abc import Iterator

def iter_sockets(ship: ShipSchema, *, leaves_only: bool = False) -> Iterator[tuple[tuple[str, ...], SchemaSocket]]:
    """Yield (socket_path, Socket) pairs across the entire ship tree depth-first."""
    # Usage:# 
    #   Visit every leaf socket (weapons, launch bays, turrets, empty hardpoints)
    #   for path, sock in iter_sockets(ship, leaves_only=True):
    #       print(" -> ".join(path), "|", sock.mounted.part_type if sock.mounted else "EMPTY")

    def walk(comp: SchemaComponent, prefix: tuple[str, ...]) -> Iterator[tuple[tuple[str, ...], SchemaSocket]]:
        for sock in comp.sockets.values():
            path = (*prefix, sock.name)
            has_children = sock.mounted is not None and bool(sock.mounted.sockets)
            if not leaves_only or not has_children:
                yield path, sock
            if sock.mounted is not None:
                yield from walk(sock.mounted, path)

    yield from walk(ship.base_hull, ())


# =============================
# Main Function
# =============================

import bfga2_crypto
from bfga2_paths import get_path

def main():
    raw_text = bfga2_crypto.read_bfga2_text_file(get_path("UnitSchemaOfficial.json"))
    raw_ships = extract_bfga2_units(raw_text)

    ships = parse_ships(raw_ships)

    # Visit every leaf socket (weapons, launch bays, turrets, empty hardpoints)
    for path, sock in iter_sockets(ships[0], leaves_only=True):
        print(" -> ".join(path), "|", sock.mounted.part_type if sock.mounted else "EMPTY")


    # print(f"Parsed {len(ships)} ships successfully!")

    # # verify round-trip fidelity
    # mismatches = [
    #     ship.unitname
    #     for raw, ship in zip(raw_ships, ships)
    #     if serialize_ship(ship) != raw
    # ]
    # print(f"Round-trip mismatches: {len(mismatches)}")
    # if mismatches:
    #     print("First Mismatch:", mismatches[0])

    # re_parsed_mismatches = [
    #     ship.unitname
    #     for ship in ships
    #     if parse_ship(serialize_ship(ship)) != ship
    # ]
    # print(f"Structural tree mismatches: {len(re_parsed_mismatches)}")
    
    # non_sequential_ids = 0
    # order_only_diffs = 0
    # other_diffs: list[str] = []

    # for raw in raw_ships:
    #     if not raw.get("unitname") or not raw.get("schema"):
    #         continue
    #     ship = parse_ship(raw)
    #     rebuilt = serialize_ship(ship)

    #     ids = [r["id"] for r in raw["schema"]]
    #     if ids != list(range(len(ids))):
    #         non_sequential_ids += 1

    #     if rebuilt != raw:
    #         # Compare rows ignoring row order and numeric id/idparent values
    #         raw_nodes = sorted((r["socket"], tuple(sorted(r["bp_schema_data"].items()))) for r in raw["schema"])
    #         reb_nodes = sorted((r["socket"], tuple(sorted(r["bp_schema_data"].items()))) for r in rebuilt["schema"])
    #         if raw_nodes == reb_nodes and {k: v for k, v in raw.items() if k != "schema"} == {k: v for k, v in rebuilt.items() if k != "schema"}:
    #             order_only_diffs += 1
    #         else:
    #             other_diffs.append(raw["unitname"])

    # print(f"Non-sequential raw IDs: {non_sequential_ids}/232")
    # print(f"Purely row-order / ID-numbering diffs: {order_only_diffs}/232")
    # print(f"Any other field diffs ({len(other_diffs)}): {other_diffs[:5]}")

    # sample_raw = next(r for r in raw_ships if r.get("unitname") == "AdeptusMechanicus_Battleship_ArkMechanicus")
    # sample_reb = serialize_ship(parse_ship(sample_raw))

    # print("Top-level key diff:", set(sample_raw.keys()) ^ set(sample_reb.keys()))
    # for k in sample_raw:
    #     if k != "schema" and sample_raw.get(k) != sample_reb.get(k):
    #         print(f"Top-level mismatch on {k!r}: raw={sample_raw.get(k)!r} vs reb={sample_reb.get(k)!r}")

    # for r_row, b_row in zip(sample_raw["schema"], sample_reb["schema"]):
    #     if r_row != b_row:
    #         print("First schema row mismatch:\n  raw:", r_row, "\n  reb:", b_row)
    #         break



if __name__ == "__main__":
    main()