import sys
sys.path.insert(0,'.')
from database import connect
with connect() as db:
 print('terms',db.scalar('SELECT COUNT(*) FROM terms'),'refs',db.scalar('SELECT COUNT(*) FROM term_references'),'empty',db.scalar("SELECT COUNT(*) FROM terms t WHERE NOT EXISTS (SELECT 1 FROM term_references r WHERE r.term_id=t.id)"))
 print('645',db.execute('SELECT content FROM term_references WHERE term_id=645 ORDER BY line_no').fetchall())
