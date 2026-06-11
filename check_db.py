import sqlite3, os

db = os.path.expanduser(r"~\.local\share\opencode\opencode.db")
conn = sqlite3.connect(db)

tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
print("Tables:", tables)

for t in tables:
    if "agent" in t.lower() or "config" in t.lower():
        cols = [c[1] for c in conn.execute(f"PRAGMA table_info({t})")]
        print(f"\nTable: {t}, cols: {cols}")
        for row in conn.execute(f"SELECT * FROM {t} LIMIT 5"):
            print(" ", row)
