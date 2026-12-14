from pathlib import Path

_DEFAULT_FILES: dict[str, Path] = {
    "ArmamentSchemaOfficial.csv": Path("Content/Data/ArmamentSchema/Official/ArmamentSchemaOfficial.csv"),
    "BatterySchemaOfficial.csv": Path("Content/Data/BatterySchema/Official/BatterySchemaOfficial.csv"),
    "ArmamentStatsOfficial.csv": Path("Content/Data/ArmamentStats/Official/ArmamentStatsOfficial.csv"),
    "langEN.xml": Path("Content/Localization/langEN.xml"),
    "UnitStatsOfficial.csv": Path("Content/Data/UnitStats/Official/UnitStatsOfficial.csv"),
    "UnitSchemaOfficial.json": Path("Content/Data/UnitSchema/Official/UnitSchemaOfficial.json")
}

try:
    import local_paths as _local
    _INITIAL_ROOT = Path(getattr(_local, "DEFAULT_ROOT", "BattleFleetGothic2"))
    _LOCAL_OVERRIDES: dict[str, str | Path] = getattr(_local, "CUSTOM_PATHS", {})
except ImportError:
    _INITIAL_ROOT = Path("BattleFleetGothic2")
    _LOCAL_OVERRIDES = {}

PATHS: dict[str, Path] = {
    "root": _INITIAL_ROOT,
    **{name: (rel_path if rel_path.is_absolute() else _INITIAL_ROOT / rel_path) for name, rel_path in _DEFAULT_FILES.items()},
    **{name: Path(custom_path) for name, custom_path in _LOCAL_OVERRIDES.items()}
}

def set_root(new_root: str | Path) -> None:
    """Set the BattleFleetGothic2 root folder and rebuild all default file paths."""
    root = Path(new_root)
    PATHS["root"] = root
    for name, rel_path in _DEFAULT_FILES.items():
        PATHS[name] = root / rel_path

def set_paths(overrides: dict[str, str | Path]) -> None:
    """Override or register one or more specific file paths by filename key"""
    for name, custom_path in overrides.items():
        PATHS[name] = Path(custom_path)

def get_path(filename: str) -> Path:
    """Return the configured path for a given filename key."""
    return PATHS[filename]