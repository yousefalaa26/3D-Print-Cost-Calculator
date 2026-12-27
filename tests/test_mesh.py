import trimesh
from mesh_estimator import analyze_mesh
from config_manager import DEFAULT_CONFIG

def test_stl_estimate(tmp_path):
 p=tmp_path/"cube.stl"
 p.write_bytes(trimesh.creation.box(extents=[20,20,20]).export(file_type="stl"))
 j=analyze_mesh(p,DEFAULT_CONFIG)
 assert abs(j.geometry["volume_cm3"]-8)<0.01
 assert j.estimated and "PRE-SLICE" in j.source
