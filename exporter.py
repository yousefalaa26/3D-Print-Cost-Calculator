import csv, json, html
from pathlib import Path
from datetime import date
def export_json(data,path): Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
def export_csv(rows,path):
 if not rows: rows=[{}]
 with open(path,"w",newline="",encoding="utf-8-sig") as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def quote_html(job,quote,client="",project="3D Printed Item"):
 return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Quote</title><style>body{{font:16px Arial;max-width:760px;margin:40px auto;color:#222}}.total{{font-size:28px;font-weight:bold}}table{{width:100%;border-collapse:collapse}}td,th{{padding:12px;border-bottom:1px solid #ddd;text-align:left}}</style><h1>3D Printing Quote</h1><p>Quote date: {date.today().isoformat()}</p><p>Client: {html.escape(client or '—')}<br>Project: {html.escape(project)}</p><table><tr><th>Item</th><th>Material</th><th>Turnaround</th><th>Price</th></tr><tr><td>{html.escape(job.filename)}</td><td>{html.escape(', '.join(sorted(set(f.material for f in job.filaments))))}</td><td>{job.total_hours:.1f} hours (estimate)</td><td>{quote['subtotal']:.2f} {quote.get('currency','')}</td></tr></table><p class="total">Total: {quote['grand_total']:.2f}</p><p>Thank you for your inquiry.</p></html>"""
def whatsapp(job,quote,client="",language="ar"):
 if language=="en": return f"Hello {client or 'there'}, your 3D printing quote is {quote['grand_total']:.2f}. Estimated turnaround: {job.total_hours:.1f} machine hours. This is a preliminary estimate if the model has not been sliced."
 return f"أهلاً {client or 'بحضرتك'}، تكلفة طلب الطباعة ثلاثية الأبعاد {quote['grand_total']:.2f}. وقت الطباعة التقديري {job.total_hours:.1f} ساعة. السعر مبدئي لو الملف لسه متعملوش Slicing."
