"""
Battlefleet Gothic Armada 2 modkit module.

Parses UnitSchema JSON data and builds ship structure from UnitSchemaOfficial.json or potentially a ship dictionary (round trip).
"""
from dataclasses import dataclass, field
import json
from itertools import count
from collections.abc import Iterator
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

# =============================
# Ship Navigation
# =============================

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

def main():
    raise NotImplementedError

if __name__ == "__main__":
    main()