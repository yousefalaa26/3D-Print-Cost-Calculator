import re, zipfile, json
from pathlib import Path
from models import PrintJob, PrintSettings, FilamentUsage
from mesh_estimator import analyze_mesh, _apply_3mf_settings


def parse_gcode_text(text, filename, config, settings=None):
    s = settings or PrintSettings()
    comments = "\n".join(line for line in text.splitlines() if line.lstrip().startswith(";"))

    def get(pattern, default=None, cast=float):
        m = re.search(pattern, comments, re.I | re.M)
        if not m:
            return default
        try:
            return cast(m.group(1))
        except (TypeError, ValueError):
            return default

    total_time = get(r";\s*estimated printing time(?: \(normal mode\))?\s*=\s*([0-9]+(?:\.[0-9]+)?)")
    if total_time is None:
        h = get(r";\s*TIME\s*:\s*(\d+)", None, int)
        total_time = float(h) if h is not None else 0
    weight = get(r";\s*total filament used \[g\]\s*=\s*([\d.]+)")
    if weight is None:
        weight = get(r";\s*filament used \[g\]\s*=\s*([\d.]+)", 0)
    length = get(r";\s*total filament used \[mm\]\s*=\s*([\d.]+)", 0)
    swaps = len(re.findall(r"^\s*T(?:[0-9]|1[0-5])\s*$", text, re.M))
    buckets = {"model": 0.0, "support": 0.0, "brim": 0.0, "tower": 0.0, "purge": 0.0}
    abs_e = True
    last_e = 0.0
    feature = "model"

    for line in text.splitlines():
        st = line.strip()
        if st.startswith(";"):
            m = re.search(r";\s*(?:FEATURE|TYPE)\s*:\s*(.+)", st, re.I)
            if m:
                f = m.group(1).lower()
                feature = ("support" if "support" in f else
                           "brim" if any(x in f for x in ("brim", "skirt", "raft")) else
                           "tower" if any(x in f for x in ("tower", "wipe")) else
                           "purge" if any(x in f for x in ("flush", "purge")) else "model")
            continue
        if st.startswith("M82"):
            abs_e = True
        elif st.startswith("M83"):
            abs_e = False
        elif st.startswith("G92") and "E" in st:
            m = re.search(r"E([-+]?\d*\.?\d+)", st)
            last_e = float(m.group(1)) if m else 0
        elif st.startswith(("G0", "G1")):
            m = re.search(r"(?:^|\s)E([-+]?\d*\.?\d+)", st)
            if m:
                e = float(m.group(1))
                delta = (e - last_e if abs_e else e)
                last_e = e if abs_e else last_e
                if delta > 0:
                    buckets[feature] += delta

    if not weight and sum(buckets.values()) > 0:
        vol = sum(buckets.values()) * 3.141592653589793 * (1.75 / 2) ** 2
        weight = vol / 1000 * config["materials"]["PLA"]["density"]
        length = sum(buckets.values())
    if weight is None:
        weight = 0
    if weight and sum(buckets.values()) == 0:
        buckets["model"] = float(weight)
    total_bucket = sum(buckets.values())
    if total_bucket > 0 and weight > 0:
        scale = weight / total_bucket
        for k in buckets:
            buckets[k] *= scale

    f = FilamentUsage(model_g=buckets["model"], support_g=buckets["support"],
                      brim_g=buckets["brim"], tower_g=buckets["tower"],
                      purge_g=buckets["purge"], length_mm=float(length or 0))
    s.nozzle_diameter = get(r";\s*nozzle_diameter\s*=\s*([\d.]+)", s.nozzle_diameter)
    s.layer_height = get(r";\s*layer_height\s*=\s*([\d.]+)", s.layer_height)
    s.printer = get(r";\s*printer_model\s*=\s*(.+)", s.printer, str)
    warnings = []
    if total_time <= 0:
        warnings.append("Print duration not found in slicer metadata; raw motion-time reconstruction is not yet reliable.")
    if weight <= 0:
        warnings.append("Filament usage not found; check slicer metadata or G-code extrusion comments.")
    return PrintJob(filename,
                    "EXACT (G-code / Slicer Metadata)" if weight > 0 and total_time > 0 else "ESTIMATED (Raw G-code / incomplete metadata)",
                    [f], float(total_time), 0, swaps, s, warnings, {}, [],
                    not (weight > 0 and total_time > 0))


def _read_3mf_project_settings(archive):
    name = next((n for n in archive.namelist()
                 if n.lower() == "metadata/project_settings.config"), None)
    if not name:
        return {}
    try:
        return json.loads(archive.read(name).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}


def _apply_project_settings_to_sliced_job(job, metadata, fallback_settings=None):
    if not metadata:
        job.warnings.append("No embedded project_settings.config found; slicer settings could not be imported.")
        return job
    s, materials, colors, applied = _apply_3mf_settings(
        metadata, fallback_settings or job.settings, "PLA", "#808080",
        (fallback_settings or job.settings).supports
    )
    job.settings = s
    if job.filaments:
        # G-code provides the authoritative total usage; use the embedded material
        # assignment for costing where the archive identifies a single filament.
        if materials:
            job.filaments[0].material = materials[0]
            job.filaments[0].name = materials[0]
        if colors:
            job.filaments[0].color = colors[0]
    job.geometry["imported_3mf_settings"] = applied
    # Keep the complete imported filament palette for the UI and preview.
    job.colors = [
        {"slot": index, "material": materials[index] if index < len(materials) else "PLA",
         "color": colors[index]}
        for index in range(len(colors))
    ]
    if not applied:
        job.warnings.append("No recognized slicer settings were found in project_settings.config.")
    return job


def parse_file(path, config, **kwargs):
    p = Path(path)
    name = p.name
    if p.suffix.lower() == ".stl":
        return analyze_mesh(p, config, **kwargs)
    if p.suffix.lower() == ".gcode":
        return parse_gcode_text(p.read_text(encoding="utf-8", errors="replace"),
                                str(p), config, kwargs.get("settings"))
    if p.suffix.lower() == ".3mf":
        with zipfile.ZipFile(p) as z:
            metadata = _read_3mf_project_settings(z)
            gc = [n for n in z.namelist()
                  if re.match(r"Metadata/plate_.*\.gcode$", n, re.I)]
            if gc:
                jobs = [
                    _apply_project_settings_to_sliced_job(
                        parse_gcode_text(z.read(n).decode("utf-8", errors="replace"),
                                         f"{name}:{n}", config, kwargs.get("settings")),
                        metadata, kwargs.get("settings")
                    )
                    for n in gc
                ]
                return aggregate_jobs(jobs, name)
        return analyze_mesh(p, config, **kwargs)
    raise ValueError(f"Unsupported file type: {p.suffix}")


def aggregate_jobs(jobs, filename):
    if len(jobs) == 1:
        return jobs[0]
    first = jobs[0]
    return PrintJob(filename, first.source, [f for j in jobs for f in j.filaments],
                    sum(j.print_seconds for j in jobs),
                    sum(j.prep_seconds for j in jobs),
                    sum(j.swaps for j in jobs), first.settings,
                    [w for j in jobs for w in j.warnings],
                    {"plates": len(jobs)}, [],
                    any(j.estimated for j in jobs))
