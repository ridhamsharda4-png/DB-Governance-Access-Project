from flask import Flask, render_template, request, jsonify
import sqlite3, os, json
from datetime import datetime, timedelta

app = Flask(__name__)
DB = os.path.join(os.path.dirname(__file__), 'accessguard.db')

def now(): return datetime.now().isoformat(timespec='minutes')
def connect():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c

def init_db():
    c=connect(); cur=c.cursor()
    cur.executescript('''
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, email TEXT, department TEXT, status TEXT, last_seen TEXT);
    CREATE TABLE IF NOT EXISTS objects(id INTEGER PRIMARY KEY, name TEXT, engine TEXT, environment TEXT, owner TEXT, sensitivity TEXT);
    CREATE TABLE IF NOT EXISTS grants(id INTEGER PRIMARY KEY, user_id INTEGER, object_id INTEGER, permission TEXT, source TEXT, granted_by TEXT, granted_at TEXT, expires_at TEXT, status TEXT, reason TEXT);
    CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, user_id INTEGER, object_id INTEGER, permission TEXT, duration TEXT, reason TEXT, status TEXT, requested_at TEXT, reviewer TEXT, reviewed_at TEXT);
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, action TEXT, actor TEXT, subject TEXT, details TEXT, timestamp TEXT);
    ''')
    if cur.execute('SELECT COUNT(*) FROM users').fetchone()[0]==0:
        users=[('Aarav Sharma','aarav@acme.test','Engineering','Active','2026-11-28 09:18'),('Meera Kapoor','meera@acme.test','Analytics','Active','2026-11-27 18:42'),('Dev Patel','dev@acme.test','Platform','Active','2026-11-26 14:02'),('Riya Singh','riya@acme.test','Finance','Active','2026-10-10 12:10'),('Kabir Malhotra','kabir@acme.test','Engineering','Inactive','2026-08-01 10:00'),('Service Bot','svc-bot@acme.test','Platform','Service','2026-11-28 10:30')]
        cur.executemany('INSERT INTO users(name,email,department,status,last_seen) VALUES(?,?,?,?,?)',users)
        objs=[('Customer DB','PostgreSQL','Production','Platform Team','Restricted'),('Analytics Warehouse','Snowflake','Production','Data Team','Confidential'),('Payments DB','MySQL','Production','Finance Ops','Restricted'),('Dev Sandbox','PostgreSQL','Development','Engineering','Internal'),('HR Records','PostgreSQL','Production','HR Team','Restricted')]
        cur.executemany('INSERT INTO objects(name,engine,environment,owner,sensitivity) VALUES(?,?,?,?,?)',objs)
        grants=[(1,1,'Read','Direct','Dev Patel',now(),(datetime.now()+timedelta(days=30)).isoformat(timespec='minutes'),'Active','Incident investigation'),(2,2,'Read + Export','Role: Analyst','Meera Kapoor',now(),None,'Active','Reporting role'),(3,3,'Admin','Direct','Admin',now(),None,'Active','Platform operations'),(4,4,'Read','Direct','Admin',now(),(datetime.now()-timedelta(days=2)).isoformat(timespec='minutes'),'Active','Temporary reconciliation'),(5,5,'Read + Write','Direct','Admin',now(),None,'Active','Legacy access'),(6,1,'Read','Service account','Admin',now(),None,'Active','Scheduled data sync'),(1,4,'Write','Direct','Dev Patel',now(),(datetime.now()+timedelta(days=1)).isoformat(timespec='minutes'),'Active','Development testing')]
        cur.executemany('INSERT INTO grants(user_id,object_id,permission,source,granted_by,granted_at,expires_at,status,reason) VALUES(?,?,?,?,?,?,?,?,?)',grants)
        cur.execute('INSERT INTO audit(action,actor,subject,details,timestamp) VALUES(?,?,?,?,?)',('Seeded demo inventory','System','Access inventory','Sample records created for prototype',now()))
    c.commit(); c.close()

@app.route('/')
def index(): return render_template('index.html')

@app.route('/api/summary')
def summary():
    c=connect();
    total=c.execute("SELECT COUNT(*) FROM grants WHERE status='Active'").fetchone()[0]
    pending=c.execute("SELECT COUNT(*) FROM requests WHERE status='Pending'").fetchone()[0]
    users=c.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    risks=c.execute("SELECT COUNT(*) FROM grants g JOIN users u ON u.id=g.user_id WHERE g.status='Active' AND (u.status='Inactive' OR g.permission LIKE '%Admin%' OR g.permission LIKE '%Write%' OR (g.expires_at IS NOT NULL AND g.expires_at < ?))",(now(),)).fetchone()[0]
    c.close(); return jsonify({'active_grants':total,'pending_requests':pending,'users':users,'risk_flags':risks})

@app.route('/api/inventory')
def inventory():
    c=connect(); rows=c.execute('''SELECT g.id,u.name,u.email,u.department,u.status user_status,o.name object_name,o.engine,o.environment,o.sensitivity,g.permission,g.source,g.granted_by,g.granted_at,g.expires_at,g.status grant_status,g.reason FROM grants g JOIN users u ON u.id=g.user_id JOIN objects o ON o.id=g.object_id ORDER BY g.id DESC''').fetchall(); c.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/users')
def users():
    c=connect(); rows=c.execute('SELECT * FROM users ORDER BY name').fetchall(); c.close(); return jsonify([dict(r) for r in rows])
@app.route('/api/objects')
def objects():
    c=connect(); rows=c.execute('SELECT * FROM objects ORDER BY name').fetchall(); c.close(); return jsonify([dict(r) for r in rows])
@app.route('/api/requests')
def requests_list():
    c=connect(); rows=c.execute('SELECT r.*,u.name user_name,o.name object_name FROM requests r JOIN users u ON u.id=r.user_id JOIN objects o ON o.id=r.object_id ORDER BY r.id DESC').fetchall(); c.close(); return jsonify([dict(r) for r in rows])
@app.route('/api/audit')
def audit():
    c=connect(); rows=c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 100').fetchall(); c.close(); return jsonify([dict(r) for r in rows])

@app.route('/api/request',methods=['POST'])
def make_request():
    d=request.json or {}; c=connect()
    try:
        cur=c.cursor(); cur.execute('INSERT INTO requests(user_id,object_id,permission,duration,reason,status,requested_at) VALUES(?,?,?,?,?,?,?)',(d['user_id'],d['object_id'],d['permission'],d['duration'],d['reason'],'Pending',now()))
        cur.execute('INSERT INTO audit(action,actor,subject,details,timestamp) VALUES(?,?,?,?,?)',('Access requested',d.get('requester','Demo requester'),d.get('object_name','Database object'),f"{d['permission']} access request; duration {d['duration']}; {d['reason']}",now())); c.commit(); rid=cur.lastrowid
        return jsonify({'ok':True,'id':rid})
    except Exception as e: c.rollback(); return jsonify({'error':str(e)}),400
    finally: c.close()

@app.route('/api/review/<int:rid>',methods=['POST'])
def review(rid):
    d=request.json or {}; decision=d.get('decision'); reviewer=d.get('reviewer','Demo approver')
    if decision not in ('Approve','Reject'): return jsonify({'error':'Invalid decision'}),400
    c=connect(); cur=c.cursor(); r=cur.execute('SELECT * FROM requests WHERE id=?',(rid,)).fetchone()
    if not r or r['status']!='Pending': c.close(); return jsonify({'error':'Request not found or already reviewed'}),404
    cur.execute('UPDATE requests SET status=?,reviewer=?,reviewed_at=? WHERE id=?',(('Approved' if decision=='Approve' else 'Rejected'),reviewer,now(),rid))
    if decision=='Approve':
        expiry=None
        dur=r['duration']
        try:
            days=int(dur.split()[0]); expiry=(datetime.now()+timedelta(days=days)).isoformat(timespec='minutes')
        except: expiry=(datetime.now()+timedelta(days=7)).isoformat(timespec='minutes')
        cur.execute('INSERT INTO grants(user_id,object_id,permission,source,granted_by,granted_at,expires_at,status,reason) VALUES(?,?,?,?,?,?,?,?,?)',(r['user_id'],r['object_id'],r['permission'],'Approved request',reviewer,now(),expiry,'Active',r['reason']))
    cur.execute('INSERT INTO audit(action,actor,subject,details,timestamp) VALUES(?,?,?,?,?)',(decision+'d request',reviewer,f'Request #{rid}',f"{r['permission']} access; {r['duration']}; {r['reason']}",now()))
    c.commit(); c.close(); return jsonify({'ok':True})

@app.route('/api/revoke/<int:gid>',methods=['POST'])
def revoke(gid):
    d=request.json or {}; actor=d.get('actor','Demo admin'); c=connect(); cur=c.cursor(); g=cur.execute('SELECT g.*,u.name,o.name object_name FROM grants g JOIN users u ON u.id=g.user_id JOIN objects o ON o.id=g.object_id WHERE g.id=?',(gid,)).fetchone()
    if not g or g['status']!='Active': c.close(); return jsonify({'error':'Grant not found or already revoked'}),404
    cur.execute("UPDATE grants SET status='Revoked' WHERE id=?",(gid,)); cur.execute('INSERT INTO audit(action,actor,subject,details,timestamp) VALUES(?,?,?,?,?)',('Access revoked',actor,g['name'],f"Revoked {g['permission']} on {g['object_name']}",now())); c.commit(); c.close(); return jsonify({'ok':True})

@app.route('/api/review-risk/<int:gid>',methods=['POST'])
def review_risk(gid):
    d=request.json or {}; c=connect(); g=c.execute('SELECT g.*,u.name,o.name object_name FROM grants g JOIN users u ON u.id=g.user_id JOIN objects o ON o.id=g.object_id WHERE g.id=?',(gid,)).fetchone()
    if not g: c.close(); return jsonify({'error':'Not found'}),404
    c.execute('INSERT INTO audit(action,actor,subject,details,timestamp) VALUES(?,?,?,?,?)',('Risk reviewed',d.get('actor','Security reviewer'),g['name'],f"Reviewed grant #{gid} on {g['object_name']}: {d.get('note','Reviewed')}",now())); c.commit(); c.close(); return jsonify({'ok':True})

if __name__=='__main__':
    init_db(); app.run(debug=True)
