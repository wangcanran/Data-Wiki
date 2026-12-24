import sys, json
sys.path.insert(0, '.')
from database import connect, reference_rows
D = json.load(open('catalog.json', encoding='utf-8'))
with connect() as db:
    for x in D:
        db.execute('DELETE FROM term_references WHERE term_id=%s', (x['id'],))
        db.many('INSERT INTO term_references(term_id,line_no,content) VALUES(%s,%s,%s)', reference_rows(x['id'], x.get('references', '')))
# The connect() context commits on exit. Verify in a new transaction.
with connect() as db:
    print('terms', db.scalar('SELECT COUNT(*) FROM terms'))
    print('references', db.scalar('SELECT COUNT(*) FROM term_references'))
    print('terms_without_references', db.scalar("SELECT COUNT(*) FROM terms t WHERE NOT EXISTS (SELECT 1 FROM term_references r WHERE r.term_id=t.id)"))
