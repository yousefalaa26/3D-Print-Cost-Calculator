import streamlit as st, tempfile, pathlib, json, io, zipfile
import pandas as pd
import matplotlib.pyplot as plt
import plotly.graph_objects as go
import trimesh
import numpy as np
from config_manager import load_config,save_config
from parser import parse_file
from pricing import calculate_cost,make_quote
from exporter import quote_html,whatsapp
from history import QuoteHistory


BED_SIZES = {
    "Bambu Lab A1": (256, 256, 256),
    "Bambu Lab A1 mini": (180, 180, 180),
    "Bambu Lab H2D Pro": (350, 320, 325),
}


def load_preview_meshes(file_bytes, filename):
    """Load preview geometry from the original STL/3MF container.

    A 3MF .model member is XML, not a standalone 3MF ZIP archive. Pass the
    complete uploaded 3MF bytes to trimesh so its 3MF loader can read package
    relationships, resources, and build items correctly.
    """
    suffix = pathlib.Path(filename).suffix.lower()
    if suffix == ".stl":
        scene = trimesh.load(
            io.BytesIO(file_bytes), file_type="stl",
            force="scene", process=True
        )
    elif suffix == ".3mf":
        # Validate the container first and give a useful message for invalid uploads.
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
                model_files = [
                    n for n in archive.namelist()
                    if n.lower().endswith(".model") and n.lower().startswith("3d/")
                ]
                if not model_files:
                    raise ValueError("The 3MF archive does not contain a 3D model file.")
                archive.testzip()
        except zipfile.BadZipFile as exc:
            raise ValueError(
                "This file is not a valid 3MF ZIP archive. Re-export it from Bambu Studio as 3MF."
            ) from exc

        # Important: load the complete .3mf archive, not the extracted .model XML.
        scene = trimesh.load(
            io.BytesIO(file_bytes), file_type="3mf",
            force="scene", process=False
        )
    else:
        return []

    if isinstance(scene, trimesh.Trimesh):
        return [scene]
    return [
        geometry for geometry in scene.geometry.values()
        if isinstance(geometry, trimesh.Trimesh)
    ]


def _normalize_color(value, fallback="#808080"):
    """Normalize common Bambu/3MF color strings to Plotly-compatible RGB."""
    if not isinstance(value, str):
        return fallback
    value = value.strip()
    if value.startswith("#") and len(value) in (7, 9):
        return value[:7]
    if len(value) == 8:
        return "#" + value[:6]
    return fallback


def _mesh_face_colors(mesh, fallback):
    """Preserve per-face colors when the 3MF loader exposes them."""
    try:
        colors = np.asarray(mesh.visual.face_colors)
        if colors.ndim == 2 and len(colors) == len(mesh.faces):
            rgb = colors[:, :3].astype(int)
            unique = np.unique(rgb, axis=0)
            # trimesh may assign a generic gray when the 3MF has palette
            # colors stored separately in Bambu project settings.
            if len(unique) == 1 and max(unique[0]) - min(unique[0]) <= 3:
                return fallback
            return ["rgb(%d,%d,%d)" % tuple(row) for row in rgb]
    except Exception:
        pass
    return fallback


def render_3d_preview(file_bytes, filename, bed_size, filament_colors=None):
    meshes = load_preview_meshes(file_bytes, filename)
    if not meshes:
        st.warning("3D preview is not available for this file type.")
        return
    palette = ["#4C9AFF", "#F5A623", "#36B37E", "#9F7AEA", "#E85D75", "#00A6A6"]
    imported_colors = [_normalize_color(c, palette[i % len(palette)])
                       for i, c in enumerate(filament_colors or [])]
    fig = go.Figure()
    all_vertices = []
    for index, mesh in enumerate(meshes):
        vertices = np.asarray(mesh.vertices)
        faces = np.asarray(mesh.faces)
        if not len(vertices) or not len(faces):
            continue
        all_vertices.append(vertices)
        fallback_color = imported_colors[index % len(imported_colors)] if imported_colors else palette[index % len(palette)]
        face_colors = _mesh_face_colors(mesh, fallback_color)
        trace_args = dict(
            x=vertices[:, 0], y=vertices[:, 1], z=vertices[:, 2],
            i=faces[:, 0], j=faces[:, 1], k=faces[:, 2],
            opacity=1.0, flatshading=False,
            name=f"Part {index + 1}", hoverinfo="name"
        )
        if isinstance(face_colors, list):
            trace_args["facecolor"] = face_colors
        else:
            trace_args["color"] = face_colors
        fig.add_trace(go.Mesh3d(**trace_args))
    if not all_vertices:
        st.warning("The file contains no renderable mesh geometry.")
        return
    vertices = np.vstack(all_vertices)
    mins, maxs = vertices.min(axis=0), vertices.max(axis=0)
    dims = maxs - mins
    bx, by, bz = bed_size
    # Build plate outline at Z=0, centered in the bed coordinate system.
    x0, x1, y0, y1 = -bx / 2, bx / 2, -by / 2, by / 2
    fig.add_trace(go.Scatter3d(
        x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0],
        z=[0, 0, 0, 0, 0], mode="lines",
        line=dict(color="#7B8794", width=5), name="Build plate", hoverinfo="name"
    ))
    fig.update_layout(
        height=560, margin=dict(l=0, r=0, t=25, b=0),
        scene=dict(
            xaxis_title="X (mm)", yaxis_title="Y (mm)", zaxis_title="Z (mm)",
            aspectmode="data",
            camera=dict(eye=dict(x=1.6, y=1.6, z=1.2)),
            bgcolor="rgba(0,0,0,0)"
        ),
        legend=dict(orientation="h", y=1.02, x=0)
    )
    st.plotly_chart(fig, use_container_width=True, config={"scrollZoom": True, "displaylogo": False})
    c1, c2, c3 = st.columns(3)
    c1.metric("Model X", f"{dims[0]:.2f} mm")
    c2.metric("Model Y", f"{dims[1]:.2f} mm")
    c3.metric("Model Z", f"{dims[2]:.2f} mm")
    fits_xy = dims[0] <= bx and dims[1] <= by
    fits_z = dims[2] <= bz
    if fits_xy and fits_z:
        st.success(f"Model dimensions fit within the selected printer volume ({bx} × {by} × {bz} mm), based on current orientation.")
    else:
        st.warning(f"Model may exceed the selected printer volume ({bx} × {by} × {bz} mm) in its current orientation.")


st.set_page_config(page_title="3D Print Calculator", page_icon="🖨️", layout="wide")
st.title("🖨️ 3D Print Cost & Client Pricing Calculator")
st.caption("Slicer figures where available; clearly labeled pre-slice estimates for raw models.")
cfg = load_config()
with st.sidebar:
    st.header("Cost settings")
    cfg["currency"] = st.selectbox("Currency", ["EGP", "USD", "EUR", "SAR"],
        index=["EGP", "USD", "EUR", "SAR"].index(cfg["currency"]) if cfg["currency"] in ["EGP", "USD", "EUR", "SAR"] else 0)
    cfg["electricity_per_kwh"] = st.number_input("Electricity / kWh", min_value=0.0, value=float(cfg["electricity_per_kwh"]))
    cfg["labor_per_hour"] = st.number_input("Labor / hour", min_value=0.0, value=float(cfg["labor_per_hour"]))
    cfg["minimum_order"] = st.number_input("Minimum order", min_value=0.0, value=float(cfg["minimum_order"]))
    printer = st.selectbox("Printer", list(cfg["printer_profiles"]))
    nozzle = st.selectbox("Nozzle", list(cfg["nozzles"]))
    material = st.selectbox("Material", list(cfg["materials"]))
    layer = st.select_slider("Layer height (mm)", [0.08, 0.12, 0.16, 0.2, 0.24, 0.28], value=0.2)
    infill = st.slider("Infill %", 0, 100, 15)
    walls = st.slider("Wall loops", 1, 8, 2)
    supports = st.selectbox("Supports", ["Auto", "None", "Light", "Heavy"])
    if st.button("Save settings"):
        save_config(cfg)
        st.success("Saved config.json")

uploads = st.file_uploader("Drop G-code, G-code.3MF, 3MF or STL files",
                           type=["gcode", "3mf", "stl"], accept_multiple_files=True)
if uploads:
    jobs = []
    for up in uploads:
        file_bytes = up.getvalue()
        suffix = pathlib.Path(up.name).suffix.lower()
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(file_bytes)
            path = tmp.name
        try:
            from models import PrintSettings
            settings = PrintSettings(
                printer=printer,
                nozzle_diameter=cfg["nozzles"][nozzle]["diameter"],
                nozzle_type=cfg["nozzles"][nozzle].get("type", nozzle.split(" ", 1)[1]),
                layer_height=layer, wall_loops=walls, infill=infill, supports=supports
            )
            job = parse_file(path, cfg, material=material, settings=settings)
            job.filename = up.name
            jobs.append((job, file_bytes))
        except Exception as e:
            st.error(f"{up.name}: {e}")

    if jobs:
        st.subheader("Quote controls")
        c1, c2, c3 = st.columns(3)
        with c1:
            quantity = st.number_input("Quantity", 1, 10000, 1)
        with c2:
            markup = st.slider("Markup %", 0, 300, 45)
        with c3:
            tier = st.selectbox("Pricing tier", ["Standard Client", "Economy / Friend", "Rush / Express", "Wholesale / Bulk"])
        client = st.text_input("Client name")
        project = st.text_input("Project name", "3D Printed Item")
        for job, file_bytes in jobs:
            cost = calculate_cost(job, cfg, quantity=quantity)
            quote = make_quote(cost, cfg, markup_pct=markup, tier=tier, quantity=quantity)
            quote["currency"] = cfg["currency"]
            st.divider()
            st.subheader(job.filename)
            st.info(f"{job.source} · {job.total_grams:.2f} g · {job.total_hours:.2f} machine hours")
            if pathlib.Path(job.filename).suffix.lower() in (".stl", ".3mf"):
                with st.expander("3D model preview & build plate", expanded=True):
                    try:
                        render_3d_preview(
                            file_bytes, job.filename,
                            BED_SIZES.get(printer, (256, 256, 256)),
                            [c.get("color", "#808080") for c in job.colors] or [f.color for f in job.filaments]
                        )
                    except Exception as preview_error:
                        # Preview is optional: never let a renderer/parser issue
                        # prevent the user from seeing the cost calculation.
                        st.error(f"Could not render 3D preview: {preview_error}")
                        st.caption("The cost estimate is still available. Try re-exporting the model as 3MF or uploading STL.")
            detected_colors = list(dict.fromkeys(
                _normalize_color(c.get("color", "#808080"))
                for c in (job.colors or [{"color": f.color} for f in job.filaments])
            ))
            st.subheader("Color & material usage")
            st.metric("Detected colors / filament slots", len(detected_colors))
            color_cols = st.columns(min(6, max(1, len(detected_colors))))
            for idx, color_value in enumerate(detected_colors):
                with color_cols[idx % len(color_cols)]:
                    st.markdown(
                        f'<div style="display:flex;align-items:center;gap:8px">'
                        f'<span style="display:inline-block;width:20px;height:20px;'
                        f'border-radius:50%;background:{color_value};border:1px solid #888"></span>'
                        f'<span>{color_value}</span></div>',
                        unsafe_allow_html=True
                    )
            st.caption("For pre-sliced 3MF this is read from the project filament palette; it is not necessarily proof that every listed color is used by the model.")
            with st.expander("Imported print settings", expanded=True):
                st.caption(job.settings.source)
                st.json({
                    "Printer": job.settings.printer,
                    "Nozzle diameter (mm)": job.settings.nozzle_diameter,
                    "Nozzle type": job.settings.nozzle_type,
                    "Layer height (mm)": job.settings.layer_height,
                    "Wall loops": job.settings.wall_loops,
                    "Infill (%)": job.settings.infill,
                    "Infill pattern": job.settings.infill_pattern,
                    "Supports": job.settings.supports,
                    "Ironing": job.settings.ironing,
                    "Fuzzy skin": job.settings.fuzzy_skin,
                    "Build plate": job.settings.plate
                })
            if job.geometry:
                st.write("Geometry", job.geometry)
            for warning in job.warnings:
                st.warning(warning)
            a, b, c, d = st.columns(4)
            a.metric("Break-even", f"{cost['breakeven']:.2f} {cfg['currency']}")
            b.metric("Client price", f"{quote['grand_total']:.2f} {cfg['currency']}")
            c.metric("Net profit", f"{quote['net_profit']:.2f} {cfg['currency']}")
            d.metric("Profit / printer hour", f"{quote['profit_per_printer_hour']:.2f}")
            rows = [("Material", cost["material_cost"]), ("Electricity", cost["electricity"]),
                    ("Depreciation", cost["depreciation"]), ("Nozzle wear", cost["nozzle_wear"]),
                    ("Maintenance", cost["maintenance"]), ("Nozzle swap", cost["nozzle_swap"]),
                    ("Overhead", cost["overhead"]), ("Labor", cost["labor"]), ("Extras", cost["extras"])]
            st.dataframe(pd.DataFrame(rows, columns=["Cost item", f"Cost ({cfg['currency']})"]), use_container_width=True)
            st.caption(f"Model: {cost['model_grams']:.2f} g · Support/brim/tower/purge: {cost['waste_grams']:.2f} g · Risk: {cost['risk_pct']:.1f}%")
            if cost["risk_reasons"]:
                st.write("Risk factors:", ", ".join(cost["risk_reasons"]))
            fig, ax = plt.subplots()
            ax.pie([max(0, x[1]) for x in rows], labels=[x[0] for x in rows], autopct="%1.0f%%")
            st.pyplot(fig)
            plt.close(fig)
            st.subheader("Client quote")
            st.markdown(f"**{quote['grand_total']:.2f} {cfg['currency']}**")
            st.text_area("WhatsApp (Arabic)", whatsapp(job, quote, client, "ar"), key=f"ar{job.filename}")
            st.text_area("WhatsApp (English)", whatsapp(job, quote, client, "en"), key=f"en{job.filename}")
            st.download_button("Download printable HTML", quote_html(job, quote, client, project),
                               file_name="quote.html", mime="text/html", key=f"html{job.filename}")
            st.download_button("Download internal JSON",
                               json.dumps({"job": job.to_dict(), "cost": cost, "quote": quote}, ensure_ascii=False, indent=2),
                               file_name="internal_breakdown.json", mime="application/json", key=f"json{job.filename}")
            if st.button(f"Save quote history — {job.filename}", key=f"save{job.filename}"):
                QuoteHistory().save({"job": job.to_dict(), "cost": cost, "quote": quote})
                st.success("Quote saved.")
