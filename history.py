import sqlite3, json
class QuoteHistory:
 def __init__(self,path="quotes.db"):
  self.db=sqlite3.connect(path);self.db.execute("CREATE TABLE IF NOT EXISTS quotes(id INTEGER PRIMARY KEY, created_at TEXT DEFAULT CURRENT_TIMESTAMP, payload TEXT NOT NULL)");self.db.commit()
 def save(self,payload):
  cur=self.db.execute("INSERT INTO quotes(payload) VALUES(?)",(json.dumps(payload,ensure_ascii=False),));self.db.commit();return cur.lastrowid
 def recent(self,limit=30):
  return self.db.execute("SELECT id,created_at,payload FROM quotes ORDER BY id DESC LIMIT ?",(limit,)).fetchall()
