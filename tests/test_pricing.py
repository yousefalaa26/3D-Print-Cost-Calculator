from models import PrintJob,PrintSettings,FilamentUsage
from pricing import calculate_cost,make_quote
from config_manager import DEFAULT_CONFIG

def job():
 return PrintJob("test.gcode","EXACT",[FilamentUsage(material="PLA",model_g=100)],3600,0,0,PrintSettings())

def test_markup_and_margin():
 c=calculate_cost(job(),DEFAULT_CONFIG)
 a=make_quote(c,DEFAULT_CONFIG,markup_pct=50,round_to=0)
 b=make_quote(c,DEFAULT_CONFIG,mode="margin",margin_pct=20,round_to=0)
 assert abs(a["pre_tax_price"]-c["breakeven"]*1.5)<1e-8
 assert abs(b["pre_tax_price"]-c["breakeven"]/0.8)<1e-8

def test_platform_grossup():
 c=calculate_cost(job(),DEFAULT_CONFIG)
 q=make_quote(c,DEFAULT_CONFIG,markup_pct=0,platform_fee_pct=20,round_to=0)
 assert abs(q["pre_tax_price"]*(1-.2)-c["breakeven"])<1e-7

def test_risk_pre_slice():
 j=job();j.estimated=True
 assert calculate_cost(j,DEFAULT_CONFIG)["risk_pct"]>=DEFAULT_CONFIG["risk"]["preslice_pct"]
