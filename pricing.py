import math

def calculate_cost(job, config, quantity=1, setup_minutes=10, post_minutes=0, assembly_minutes=0, extras=None, risk_override=None, installed_nozzle="0.4 Stainless Steel"):
 extras=extras or []
 hours=job.total_hours
 printer=config["printer_profiles"].get(job.settings.printer,next(iter(config["printer_profiles"].values())))
 material_cost=0; material_rows=[]
 for f in job.filaments:
  mat=config["materials"].get(f.material,config["materials"]["PLA"])
  grams=f.total_g
  cost=grams*mat["spool_price"]/mat["spool_weight"]
  material_cost+=cost; material_rows.append({"material":f.material,"color":f.color,"grams":grams,"cost":cost})
 energy_w=printer["watts_petg"] if any("PETG" in f.material for f in job.filaments) else printer["watts_pla"]
 electricity=energy_w/1000*hours*config["electricity_per_kwh"]
 depreciation=printer["price"]/printer["lifetime_hours"]*hours
 nozzle_key=next((k for k,v in config["nozzles"].items() if abs(v["diameter"]-job.settings.nozzle_diameter)<0.001 and job.settings.nozzle_type in k),installed_nozzle)
 nozzle=config["nozzles"].get(nozzle_key,config["nozzles"][installed_nozzle])
 abrasive=any(config["materials"].get(f.material,{}).get("abrasive",False) for f in job.filaments)
 wear_mult=2.5 if abrasive and not nozzle.get("abrasive",False) else 1.0
 nozzle_wear=nozzle["price"]/nozzle["lifetime_hours"]*hours*wear_mult
 maintenance=printer["maintenance_per_hour"]*hours
 swap_cost=0 if nozzle_key==installed_nozzle else nozzle.get("swap_fee",0)+nozzle.get("swap_minutes",0)/60*config["labor_per_hour"]
 overhead=config["overhead_per_hour"]*hours
 labor=((setup_minutes+post_minutes+assembly_minutes)/60)*config["labor_per_hour"]
 extras_cost=sum(float(x.get("cost",0)) for x in extras)
 waste_grams=sum(f.support_g+f.brim_g+f.tower_g+f.purge_g for f in job.filaments)
 model_grams=sum(f.model_g for f in job.filaments)
 waste_cost=sum((f.support_g+f.brim_g+f.tower_g+f.purge_g)*config["materials"].get(f.material,config["materials"]["PLA"])["spool_price"]/config["materials"].get(f.material,config["materials"]["PLA"])["spool_weight"] for f in job.filaments)
 risk_reasons=[]; risk=0; r=config["risk"]
 if job.settings.nozzle_diameter<=0.2: risk+=r["small_nozzle_pct"];risk_reasons.append(f"+{r['small_nozzle_pct']}% small nozzle")
 if job.settings.layer_height<=0.12: risk+=r["fine_layer_pct"];risk_reasons.append(f"+{r['fine_layer_pct']}% fine layer height")
 if job.settings.supports.lower() in ("heavy","tree","normal"): risk+=r["heavy_support_pct"];risk_reasons.append(f"+{r['heavy_support_pct']}% support complexity")
 if job.swaps>=60: risk+=r["many_swaps_pct"];risk_reasons.append(f"+{r['many_swaps_pct']}% many color swaps")
 if job.estimated: risk+=r["preslice_pct"];risk_reasons.append(f"+{r['preslice_pct']}% pre-slice uncertainty")
 if any("PETG" in f.material for f in job.filaments) and job.geometry.get("dimensions_mm",[0,0,0])[2]>150: risk+=r["tall_petg_pct"];risk_reasons.append(f"+{r['tall_petg_pct']}% tall PETG part")
 if abrasive and not nozzle.get("abrasive",False): risk_reasons.append("WARNING: abrasive filament with non-hardened nozzle")
 if any("PETG" in f.material for f in job.filaments) and job.settings.infill_pattern.lower()=="grid": risk_reasons.append("WARNING: Grid infill with PETG may increase collision risk")
 if risk_override is not None: risk=float(risk_override);risk_reasons.append("Manual risk override")
 subtotal=material_cost+electricity+depreciation+nozzle_wear+maintenance+swap_cost+overhead+labor+extras_cost
 breakeven=subtotal*(1+config["extra_waste_pct"]/100)*(1+risk/100)
 return {"currency":config["currency"],"quantity":quantity,"material_cost":material_cost,"material_rows":material_rows,"model_grams":model_grams,"waste_grams":waste_grams,"waste_cost_included":waste_cost,"electricity":electricity,"depreciation":depreciation,"nozzle_wear":nozzle_wear,"maintenance":maintenance,"nozzle_swap":swap_cost,"overhead":overhead,"labor":labor,"extras":extras_cost,"subtotal":subtotal,"extra_waste_pct":config["extra_waste_pct"],"risk_pct":risk,"risk_reasons":risk_reasons,"breakeven":breakeven,"hours":hours,"warnings":job.warnings}

def make_quote(cost, config, mode="markup", markup_pct=45, margin_pct=30, tier="Standard Client", quantity=1, platform_fee_pct=0, tax_pct=0, round_to=None):
 if mode=="margin":
  if margin_pct>=100: raise ValueError("Margin must be below 100%.")
  base=cost["breakeven"]/(1-margin_pct/100)
 else: base=cost["breakeven"]*(1+markup_pct/100)
 tier_cfg=config["pricing"]
 if tier=="Economy / Friend": base=cost["breakeven"]*(1+tier_cfg["economy_markup"])
 elif tier=="Rush / Express": base*=1+tier_cfg["rush_surcharge"]
 elif tier=="Wholesale / Bulk":
  discount=max((d for q,d in tier_cfg["bulk"] if quantity>=q),default=0)
  base*=1-discount
 if platform_fee_pct>=100: raise ValueError("Platform fee must be below 100%.")
 before_tax=base/(1-platform_fee_pct/100) if platform_fee_pct else base
 tax=before_tax*tax_pct/100
 total=before_tax+tax
 minimum=config["minimum_order"];minimum_applied=total<minimum
 total=max(total,minimum)
 step=config["pricing"]["round_to"] if round_to is None else round_to
 if step: total=math.ceil(total/step)*step
 profit=before_tax-cost["breakeven"]
 return {"unit_price":total/max(1,quantity),"subtotal":total,"tax":tax,"grand_total":total,"pre_tax_price":before_tax,"net_profit":profit,"margin_pct":profit/before_tax*100 if before_tax else 0,"markup_pct":profit/cost["breakeven"]*100 if cost["breakeven"] else 0,"profit_per_printer_hour":profit/cost["hours"] if cost["hours"] else 0,"minimum_applied":minimum_applied,"tier":tier,"quantity":quantity}
