import streamlit as st, tempfile, pathlib, json
import pandas as pd
import matplotlib.pyplot as plt
from config_manager import load_config,save_config
from parser import parse_file
from pricing import calculate_cost,make_quote
from exporter import quote_html,whatsapp
from history import QuoteHistory

st.set_page_config(page_title="3D Print Calculator",page_icon="🖨️",layout="wide")
st.title("🖨️ 3D Print Cost & Client Pricing Calculator")
st.caption("Slicer figures where available; clearly labeled pre-slice estimates for raw models.")
cfg=load_config()
with st.sidebar:
 st.header("Cost settings")
 cfg["currency"]=st.selectbox("Currency",["EGP","USD","EUR","SAR"],index=["EGP","USD","EUR","SAR"].index(cfg["currency"]) if cfg["currency"] in ["EGP","USD","EUR","SAR"] else 0)
 cfg["electricity_per_kwh"]=st.number_input("Electricity / kWh",min_value=0.0,value=float(cfg["electricity_per_kwh"]))
 cfg["labor_per_hour"]=st.number_input("Labor / hour",min_value=0.0,value=float(cfg["labor_per_hour"]))
 cfg["minimum_order"]=st.number_input("Minimum order",min_value=0.0,value=float(cfg["minimum_order"]))
 printer=st.selectbox("Printer",list(cfg["printer_profiles"]))
 nozzle=st.selectbox("Nozzle",list(cfg["nozzles"]))
 material=st.selectbox("Material",list(cfg["materials"]))
 layer=st.select_slider("Layer height (mm)",[0.08,0.12,0.16,0.2,0.24,0.28],value=0.2)
 infill=st.slider("Infill %",0,100,15)
 walls=st.slider("Wall loops",1,8,2)
 supports=st.selectbox("Supports",["Auto","None","Light","Heavy"])
 if st.button("Save settings"): save_config(cfg);st.success("Saved config.json")
uploads=st.file_uploader("Drop G-code, G-code.3MF, 3MF or STL files",type=["gcode","3mf","stl"],accept_multiple_files=True)
if uploads:
 jobs=[]
 for up in uploads:
  suffix=pathlib.Path(up.name).suffix.lower()
  with tempfile.NamedTemporaryFile(delete=False,suffix=suffix) as tmp: tmp.write(up.getvalue()); path=tmp.name
  try:
   from models import PrintSettings
   settings=PrintSettings(printer=printer,nozzle_diameter=cfg["nozzles"][nozzle]["diameter"],nozzle_type=cfg["nozzles"][nozzle].get("type",nozzle.split(" ",1)[1]),layer_height=layer,wall_loops=walls,infill=infill,supports=supports)
   job=parse_file(path,cfg,material=material,settings=settings)
   job.filename=up.name;jobs.append(job)
  except Exception as e: st.error(f"{up.name}: {e}")
 if jobs:
  st.subheader("Quote controls")
  c1,c2,c3=st.columns(3)
  with c1: quantity=st.number_input("Quantity",1,10000,1)
  with c2: markup=st.slider("Markup %",0,300,45)
  with c3: tier=st.selectbox("Pricing tier",["Standard Client","Economy / Friend","Rush / Express","Wholesale / Bulk"])
  client=st.text_input("Client name");project=st.text_input("Project name","3D Printed Item")
  for job in jobs:
   cost=calculate_cost(job,cfg,quantity=quantity)
   quote=make_quote(cost,cfg,markup_pct=markup,tier=tier,quantity=quantity)
   quote["currency"]=cfg["currency"]
   st.divider();st.subheader(job.filename)
   st.info(f"{job.source} · {job.total_grams:.2f} g · {job.total_hours:.2f} machine hours")
   with st.expander("Imported print settings", expanded=True):
    st.caption(job.settings.source)
    st.json({"Printer":job.settings.printer,"Nozzle diameter (mm)":job.settings.nozzle_diameter,"Nozzle type":job.settings.nozzle_type,"Layer height (mm)":job.settings.layer_height,"Wall loops":job.settings.wall_loops,"Infill (%)":job.settings.infill,"Infill pattern":job.settings.infill_pattern,"Supports":job.settings.supports,"Ironing":job.settings.ironing,"Fuzzy skin":job.settings.fuzzy_skin,"Build plate":job.settings.plate})
   if job.geometry: st.write("Geometry",job.geometry)
   for w in job.warnings: st.warning(w)
   a,b,c,d=st.columns(4)
   a.metric("Break-even",f"{cost['breakeven']:.2f} {cfg['currency']}")
   b.metric("Client price",f"{quote['grand_total']:.2f} {cfg['currency']}")
   c.metric("Net profit",f"{quote['net_profit']:.2f} {cfg['currency']}")
   d.metric("Profit / printer hour",f"{quote['profit_per_printer_hour']:.2f}")
   rows=[("Material",cost["material_cost"]),("Electricity",cost["electricity"]),("Depreciation",cost["depreciation"]),("Nozzle wear",cost["nozzle_wear"]),("Maintenance",cost["maintenance"]),("Nozzle swap",cost["nozzle_swap"]),("Overhead",cost["overhead"]),("Labor",cost["labor"]),("Extras",cost["extras"])]
   st.dataframe(pd.DataFrame(rows,columns=["Cost item",f"Cost ({cfg['currency']})"]),use_container_width=True)
   st.caption(f"Model: {cost['model_grams']:.2f} g · Support/brim/tower/purge: {cost['waste_grams']:.2f} g · Risk: {cost['risk_pct']:.1f}%")
   if cost["risk_reasons"]: st.write("Risk factors:",", ".join(cost["risk_reasons"]))
   fig,ax=plt.subplots();ax.pie([max(0,x[1]) for x in rows],labels=[x[0] for x in rows],autopct="%1.0f%%");st.pyplot(fig);plt.close(fig)
   st.subheader("Client quote");st.markdown(f"**{quote['grand_total']:.2f} {cfg['currency']}**")
   st.text_area("WhatsApp (Arabic)",whatsapp(job,quote,client,"ar"),key=f"ar{job.filename}")
   st.text_area("WhatsApp (English)",whatsapp(job,quote,client,"en"),key=f"en{job.filename}")
   st.download_button("Download printable HTML",quote_html(job,quote,client,project),file_name="quote.html",mime="text/html",key=f"html{job.filename}")
   st.download_button("Download internal JSON",json.dumps({"job":job.to_dict(),"cost":cost,"quote":quote},ensure_ascii=False,indent=2),file_name="internal_breakdown.json",mime="application/json",key=f"json{job.filename}")
   if st.button(f"Save quote history — {job.filename}",key=f"save{job.filename}"):
    QuoteHistory().save({"job":job.to_dict(),"cost":cost,"quote":quote});st.success("Quote saved.")
