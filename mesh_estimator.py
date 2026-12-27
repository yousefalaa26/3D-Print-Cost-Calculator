import io, json, zipfile
from pathlib import Path
import trimesh
from models import PrintJob, PrintSettings, FilamentUsage


def _load_mesh(data, file_type):
    mesh = trimesh.load(io.BytesIO(data), file_type=file_type, force="scene", process=True)
    if isinstance(mesh, trimesh.Scene):
        return [g.copy() for g in mesh.geometry.values() if isinstance(g, trimesh.Trimesh)]
    return [mesh]


def _config_value(metadata, key, default=None):
    """Read Bambu project settings, which may be scalar, list, or JSON-encoded."""
    value = metadata.get(key, default)
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith("[") or stripped.startswith("{"):
            try:
                value = json.loads(stripped)
            except (TypeError, ValueError):
                pass
    if isinstance(value, list):
        return value[0] if value else default
    return value


def _config_list(metadata, key):
    value = metadata.get(key, [])
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            value = [value]
    if not isinstance(value, list):
        value = [value]
    return value


def _as_float(value, fallback):
    try:
        if isinstance(value, str):
            value = value.strip().replace("%", "")
        return float(value)
    except (TypeError, ValueError):
        return fallback


def _as_bool(value, fallback=False):
    if value is None:
        return fallback
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on", "enabled")


def _apply_3mf_settings(metadata, settings, material, color, supports):
    """Apply settings embedded by slicers (especially Bambu Studio) over UI defaults."""
    s = settings or PrintSettings()
    applied = []

    mappings = [
        ("printer_model", "printer", str),
        ("nozzle_diameter", "nozzle_diameter", float),
        ("layer_height", "layer_height", float),
        ("wall_loops", "wall_loops", int),
        ("sparse_infill_density", "infill", lambda v: _as_float(v, s.infill)),
        ("sparse_infill_pattern", "infill_pattern", str),
        ("bed_type", "plate", str),
        ("curr_bed_type", "plate", str),
        ("nozzle_type", "nozzle_type", str),
    ]
    for source_key, target_key, caster in mappings:
        raw = _config_value(metadata, source_key)
        if raw is None:
            continue
        try:
            setattr(s, target_key, caster(raw))
            applied.append(source_key)
        except (TypeError, ValueError):
            continue

    enable_support = _config_value(metadata, "enable_support")
    support_type = _config_value(metadata, "support_type")
    if enable_support is not None:
        if not _as_bool(enable_support):
            s.supports = "None"
        elif support_type:
            st = str(support_type).lower()
            s.supports = "Tree" if "tree" in st else "Auto" if "auto" in st else "Normal"
        else:
            s.supports = supports
        applied.append("enable_support")
    elif support_type:
        st = str(support_type).lower()
        s.supports = "Tree" if "tree" in st else "Auto" if "auto" in st else "Normal"
        applied.append("support_type")
    else:
        s.supports = supports

    ironing = _config_value(metadata, "ironing_type")
    if ironing is not None:
        s.ironing = str(ironing).lower() not in ("no ironing", "none", "0", "")
        applied.append("ironing_type")
    fuzzy = _config_value(metadata, "fuzzy_skin")
    if fuzzy is not None:
        s.fuzzy_skin = str(fuzzy).lower() not in ("none", "off", "0", "false", "")
        applied.append("fuzzy_skin")

    filament_types = [str(v) for v in _config_list(metadata, "filament_type") if v]
    filament_colors = [str(v) for v in _config_list(metadata, "filament_colour") if v]
    detected_colors = filament_colors or [color]
    materials = filament_types or [material]
    if applied:
        s.source = "Imported from 3MF project settings: " + ", ".join(dict.fromkeys(applied))
    else:
        s.source = "User-selected settings (no supported slicer settings found)"
    return s, materials, detected_colors, applied


def analyze_mesh(path, config, scale=1.0, material="PLA", color="#808080",
                 colors_override=1, supports="Auto", settings=None):
    path = Path(path)
    raw = path.read_bytes()
    parts = []
    metadata = {}

    if path.suffix.lower() == ".stl":
        try:
            parts = _load_mesh(raw, "stl")
        except Exception as e:
            raise ValueError(f"Invalid STL: {e}")
        s = settings or PrintSettings()
        s.source = "User-selected pre-slice settings"
        materials, detected, applied = [material], [color], []
    else:
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                names = z.namelist()
                model_file = next((n for n in names if n.lower().endswith(".model") and n.startswith("3D/")), None)
                if not model_file:
                    raise ValueError("3MF archive has no 3D model")
                try:
                    scene = trimesh.load(io.BytesIO(z.read(model_file)), file_type="3mf",
                                         force="scene", process=False)
                    parts = [g.copy() for g in scene.geometry.values()
                             if isinstance(g, trimesh.Trimesh)]
                except Exception:
                    parts = _load_mesh(raw, "3mf")

                settings_file = next((n for n in names
                                      if n.lower() == "metadata/project_settings.config"), None)
                if settings_file:
                    try:
                        metadata = json.loads(z.read(settings_file).decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        metadata = {}
        except zipfile.BadZipFile:
            raise ValueError("Corrupted 3MF ZIP archive")

        s, materials, detected, applied = _apply_3mf_settings(
            metadata, settings, material, color, supports
        )

    if not parts:
        raise ValueError("No mesh geometry could be read")

    parts = [p.apply_scale(scale) for p in parts]
    bounds = [p.bounds for p in parts]
    dims = [max(b[1][i] for b in bounds) - min(b[0][i] for b in bounds)
            for i in range(3)]
    volume = sum(abs(float(p.volume)) if p.is_watertight
                 else float(p.convex_hull.volume) * 0.75 for p in parts)
    area = sum(float(p.area) for p in parts)
    watertight = all(p.is_watertight for p in parts)
    triangles = sum(len(p.faces) for p in parts)

    warnings = []
    if min(dims) < 2 or max(dims) > 1500:
        warnings.append("Suspicious dimensions: possible STL unit mismatch; check scale.")
    if not watertight:
        warnings.append("One or more meshes are not watertight; volume is approximate.")
    if path.suffix.lower() == ".3mf":
        if not applied:
            warnings.append("No recognized slicer settings were found in this 3MF; UI settings were used.")
        warnings.append("This 3MF contains model/settings data but no sliced G-code; time and filament usage remain estimates.")

    detected = list(dict.fromkeys(str(c) for c in detected if c)) or [color]
    materials = materials or [material]
    n = max(1, len(detected), len(materials))
    if colors_override and colors_override > n:
        n = colors_override
        detected += [color] * (n - len(detected))
    if len(detected) < n:
        detected += [color] * (n - len(detected))
    if len(materials) < n:
        materials += [materials[-1] if materials else material] * (n - len(materials))

    # Trimesh reports volume in mm^3 and surface area in mm^2.
    # Convert the solid volume to cm^3 before combining it with the shell
    # estimate (area * wall thickness / 1000 is already cm^3).
    solid_volume_cm3 = volume / 1000.0
    width = s.nozzle_diameter * 1.05
    shell_cm3 = min(solid_volume_cm3, area * (s.wall_loops * width) / 1000.0)
    interior_cm3 = max(0.0, solid_volume_cm3 - shell_cm3)
    model_cm3 = min(solid_volume_cm3, shell_cm3 + interior_cm3 * (s.infill / 100.0))

    support_mode = str(s.supports).lower()
    support_factor = {"light": 0.5, "heavy": 1.8}.get(support_mode, 1.0)
    support_cm3 = 0 if support_mode in ("none", "off", "disabled") else (
        model_cm3 * config["estimator"]["support_factor"] * support_factor
    )

    # Estimate each filament slot using its own material density where available.
    total_density = sum(config["materials"].get(m, config["materials"]["PLA"])["density"]
                        for m in materials[:n])
    density = total_density / n if n else config["materials"]["PLA"]["density"]
    model_g = model_cm3 * density
    support_g = support_cm3 * density

    flow = config["estimator"]["flow_mm3_s"].get(str(s.nozzle_diameter), 12)
    extruded_mm3 = (model_cm3 + support_cm3) * 1000
    print_seconds = extruded_mm3 / max(0.1, flow) * 1.8
    swaps = max(0, int((dims[2] / max(0.04, s.layer_height) - 1) * (n - 1))) if n > 1 else 0
    purge = swaps * config["estimator"]["flush_g_per_swap"]
    tower = config["estimator"]["prime_tower_g"] if n > 1 else 0
    print_seconds += swaps * config["estimator"]["seconds_per_swap"]
    prep = config["estimator"]["prep_minutes"] * 60

    filaments = []
    for i in range(n):
        mat = materials[i]
        filaments.append(FilamentUsage(
            name=f"{mat} {i + 1}", color=detected[i], slot=i, material=mat,
            model_g=model_g / n, support_g=support_g / n,
            tower_g=tower / n, purge_g=purge / n
        ))

    source = "PRE-SLICE ESTIMATE (3MF Mesh + Imported Settings)" if path.suffix.lower() == ".3mf" else "PRE-SLICE ESTIMATE (STL Mesh)"
    job = PrintJob(
        str(path), source, filaments, print_seconds, prep, swaps, s, warnings,
        {"dimensions_mm": [round(x, 2) for x in dims],
         "volume_cm3": volume / 1000, "surface_area_cm2": area / 100,
         "triangles": triangles, "parts": len(parts), "watertight": watertight,
         "imported_3mf_settings": applied},
        [{"color": f.color, "slot": f.slot, "material": f.material} for f in filaments],
        True
    )
    if n > 1:
        job.warnings.append("Multi-color purge and tower values are heuristic estimates; confirm against sliced G-code.")
    return job
