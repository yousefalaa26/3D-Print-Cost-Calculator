import json
from pathlib import Path
DEFAULT_CONFIG = {
 "currency":"EGP","electricity_per_kwh":2.0,"labor_per_hour":80.0,"overhead_per_hour":5.0,"minimum_order":50.0,"extra_waste_pct":4.0,
 "printer_profiles":{
  "Bambu Lab A1":{"price":18000,"lifetime_hours":4000,"watts_pla":120,"watts_petg":160,"maintenance_per_hour":2.0},
  "Bambu Lab A1 mini":{"price":14000,"lifetime_hours":4000,"watts_pla":100,"watts_petg":140,"maintenance_per_hour":1.7},
  "Bambu Lab H2D Pro":{"price":90000,"lifetime_hours":5000,"watts_pla":250,"watts_petg":350,"maintenance_per_hour":5.0}},
 "nozzles":{
  "0.2 Stainless Steel":{"diameter":0.2,"price":350,"lifetime_hours":800,"abrasive":False,"risk_pct":2,"swap_fee":30,"swap_minutes":10,"detail_pct":12},
  "0.4 Stainless Steel":{"diameter":0.4,"price":300,"lifetime_hours":1000,"abrasive":False,"risk_pct":0,"swap_fee":0,"swap_minutes":0,"detail_pct":0},
  "0.4 Hardened Steel":{"diameter":0.4,"price":450,"lifetime_hours":1200,"abrasive":True,"risk_pct":0,"swap_fee":30,"swap_minutes":10,"detail_pct":0},
  "0.6 Hardened Steel":{"diameter":0.6,"price":450,"lifetime_hours":1200,"abrasive":True,"risk_pct":0,"swap_fee":30,"swap_minutes":10,"detail_pct":0},
  "0.8 Hardened Steel":{"diameter":0.8,"price":450,"lifetime_hours":1200,"abrasive":True,"risk_pct":1,"swap_fee":30,"swap_minutes":10,"detail_pct":0}},
 "materials":{
  "PLA":{"spool_price":450,"spool_weight":1000,"density":1.24,"abrasive":False},"PLA Matte":{"spool_price":550,"spool_weight":1000,"density":1.28,"abrasive":False},
  "PETG":{"spool_price":500,"spool_weight":1000,"density":1.27,"abrasive":False},"ABS":{"spool_price":550,"spool_weight":1000,"density":1.04,"abrasive":False},
  "TPU":{"spool_price":700,"spool_weight":1000,"density":1.21,"abrasive":False},"PA-CF":{"spool_price":1200,"spool_weight":1000,"density":1.15,"abrasive":True},
  "Support":{"spool_price":650,"spool_weight":1000,"density":1.20,"abrasive":False}},
 "estimator":{"overhang_angle":45,"flow_mm3_s":{"0.2":5,"0.4":12,"0.6":18,"0.8":24},"seconds_per_swap":12,"flush_g_per_swap":0.35,"prime_tower_g":2.5,"support_factor":0.12,"prep_minutes":8},
 "risk":{"fine_layer_pct":2,"small_nozzle_pct":2,"heavy_support_pct":3,"many_swaps_pct":3,"preslice_pct":5,"tall_petg_pct":2},
 "pricing":{"economy_markup":0.15,"standard_markup":0.45,"rush_markup":0.85,"rush_surcharge":0.4,"bulk":[[5,0.05],[10,0.10],[25,0.15]],"round_to":5}
}
def load_config(path="config.json"):
 p=Path(path)
 if not p.exists(): save_config(DEFAULT_CONFIG,p)
 with p.open(encoding="utf-8") as f: data=json.load(f)
 return deep_merge(DEFAULT_CONFIG,data)
def save_config(config,path="config.json"):
 Path(path).write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding="utf-8")
def deep_merge(base,override):
 out=dict(base)
 for k,v in override.items(): out[k]=deep_merge(base[k],v) if isinstance(v,dict) and isinstance(base.get(k),dict) else v
 return out
