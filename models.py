from dataclasses import dataclass, field, asdict
from typing import Any

@dataclass
class FilamentUsage:
    name: str = "PLA"
    color: str = "#808080"
    slot: int = 0
    material: str = "PLA"
    model_g: float = 0.0
    support_g: float = 0.0
    brim_g: float = 0.0
    tower_g: float = 0.0
    purge_g: float = 0.0
    length_mm: float = 0.0
    @property
    def total_g(self): return self.model_g+self.support_g+self.brim_g+self.tower_g+self.purge_g

@dataclass
class PrintSettings:
    printer: str = "Bambu Lab A1"
    nozzle_diameter: float = 0.4
    nozzle_type: str = "Stainless Steel"
    layer_height: float = 0.2
    wall_loops: int = 2
    infill: float = 15.0
    infill_pattern: str = "Gyroid"
    supports: str = "Auto"
    ironing: bool = False
    fuzzy_skin: bool = False
    plate: str = "Textured PEI"
    source: str = "Default / user-selected"

@dataclass
class PrintJob:
    filename: str
    source: str
    filaments: list[FilamentUsage] = field(default_factory=list)
    print_seconds: float = 0.0
    prep_seconds: float = 0.0
    swaps: int = 0
    settings: PrintSettings = field(default_factory=PrintSettings)
    warnings: list[str] = field(default_factory=list)
    geometry: dict[str, Any] = field(default_factory=dict)
    colors: list[dict[str, Any]] = field(default_factory=list)
    estimated: bool = False
    @property
    def total_grams(self): return sum(f.total_g for f in self.filaments)
    @property
    def total_hours(self): return (self.print_seconds+self.prep_seconds)/3600
    def to_dict(self): return asdict(self)
