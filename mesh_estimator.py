import io, zipfile, xml.etree.ElementTree as ET
from pathlib import Path
import trimesh
from models import PrintJob, PrintSettings, FilamentUsage

def _load_mesh(data,file_type):
 mesh=trimesh.load(io.BytesIO(data),file_type=file_type,force="scene",process=True)
 if isinstance(mesh,trimesh.Scene):return [g.copy() for g in mesh.geometry.values() if isinstance(g,trimesh.Trimesh)]
 return [mesh]

def analyze_mesh(path,config,scale=1.0,material="PLA",color="#808080",colors_override=1,supports="Auto",settings=None):
 path=Path(path);raw=path.read_bytes();parts=[];metadata={};detected=[]
 if path.suffix.lower()==".stl":
  try:parts=_load_mesh(raw,"stl")
  except Exception as e:raise ValueError(f"Invalid STL: {e}")
 else:
  try:
   with zipfile.ZipFile(io.BytesIO(raw)) as z:
    names=z.namelist()
    if not any(n.lower().endswith(".model") and n.startswith("3D/") for n in names):raise ValueError("3MF archive has no 3D model")
    try:
     scene=trimesh.load(io.BytesIO(z.read("3D/3dmodel.model")),file_type="3mf",force="scene",process=False)
     parts=[g.copy() for g in scene.geometry.values() if isinstance(g,trimesh.Trimesh)]
    except Exception:parts=_load_mesh(raw,"3mf")
    if "Metadata/project_settings.config" in names:
     import json
     metadata=json.loads(z.read("Metadata/project_settings.config"))
    for key in ("filament_colour","filament_type"):
     if key in metadata:
      vals=metadata[key]
      if isinstance(vals,str):
       try:vals=__import__("json").loads(vals)
       except Exception:vals=[vals]
      if key=="filament_colour":detected=vals
  except zipfile.BadZipFile:raise ValueError("Corrupted 3MF ZIP archive")
 if not parts:raise ValueError("No mesh geometry could be read")
 parts=[p.apply_scale(scale) for p in parts];bounds=[p.bounds for p in parts]
 dims=[max(b[1][i] for b in bounds)-min(b[0][i] for b in bounds) for i in range(3)]
 volume=sum(abs(float(p.volume)) if p.is_watertight else float(p.convex_hull.volume)*0.75 for p in parts)
 area=sum(float(p.area) for p in parts);watertight=all(p.is_watertight for p in parts);triangles=sum(len(p.faces) for p in parts)
 warnings=[]
 if min(dims)<2 or max(dims)>1500:warnings.append("Suspicious dimensions: possible STL unit mismatch; check scale.")
 if not watertight:warnings.append("One or more meshes are not watertight; volume is approximate.")
 if not detected:detected=[color]
 n=max(1,colors_override if colors_override else len(set(detected)))
 detected=list(dict.fromkeys(str(c) for c in detected)) or [color]
 if colors_override and colors_override>len(detected):detected += [f"Color {i+1}" for i in range(len(detected),colors_override)]
 n=max(n,len(detected));s=settings or PrintSettings();s.source="User-selected pre-slice settings"
 width=s.nozzle_diameter*1.05;shell=min(volume,area*(s.wall_loops*width)/1000.0);interior=max(0,volume-shell)
 model_cm3=min(volume,shell+interior*(s.infill/100))
 support_mode=supports.lower()
 support_cm3=0 if support_mode=="none" else model_cm3*config["estimator"]["support_factor"]*({"light":0.5,"heavy":1.8}.get(support_mode,1.0))
 density=config["materials"].get(material,config["materials"]["PLA"])["density"]
 model_g=model_cm3*density;support_g=support_cm3*density
 flow=config["estimator"]["flow_mm3_s"].get(str(s.nozzle_diameter),12)
 extruded_mm3=(model_cm3+support_cm3)*1000
 print_seconds=extruded_mm3/max(0.1,flow)*1.8
 swaps=max(0,int((dims[2]/max(0.04,s.layer_height)-1)*(n-1))) if n>1 else 0
 purge=swaps*config["estimator"]["flush_g_per_swap"];tower=config["estimator"]["prime_tower_g"] if n>1 else 0
 print_seconds+=swaps*config["estimator"]["seconds_per_swap"];prep=config["estimator"]["prep_minutes"]*60
 filaments=[]
 for i,c in enumerate(detected[:n]):
  filaments.append(FilamentUsage(name=f"{material} {i+1}",color=c if c.startswith("#") else color,slot=i,material=material,model_g=model_g/n,support_g=support_g/n,tower_g=tower/n,purge_g=purge/n))
 job=PrintJob(str(path),"PRE-SLICE ESTIMATE (3MF Mesh)" if path.suffix.lower()==".3mf" else "PRE-SLICE ESTIMATE (STL Mesh)",filaments,print_seconds,prep,swaps,s,warnings,{"dimensions_mm":[round(x,2) for x in dims],"volume_cm3":volume/1000,"surface_area_cm2":area/100,"triangles":triangles,"parts":len(parts),"watertight":watertight},[{"color":f.color,"slot":f.slot,"material":material} for f in filaments],True)
 if n>1:job.warnings.append("Multi-color purge and tower values are heuristic estimates; confirm after slicing.")
 return job
