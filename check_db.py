import sqlite3

conn = sqlite3.connect('price_tracker.db')
cursor = conn.cursor()

print('=== TABLES ===')
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
print(cursor.fetchall())

print('\n=== PRODUCTS ===')
cursor.execute('SELECT * FROM products')
for row in cursor.fetchall():
    print(row)

print('\n=== SCRAPE RUNS ===')
cursor.execute('SELECT * FROM scrape_runs')
for row in cursor.fetchall():
    print(row)

print('\n=== PRICE RECORDS ===')
cursor.execute('SELECT * FROM price_records')
for row in cursor.fetchall():
    print(row)

conn.close()