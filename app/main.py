import os, sqlite3, secrets, hashlib, hmac
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
DB = os.getenv("DATABASE_PATH", str(ROOT / "vtan.db"))
ADMIN_USER = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASSWORD", "please-change-this")
TOKENS = set()
app = FastAPI(title="VTAN Store API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

def conn():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c

def init():
    Path(DB).parent.mkdir(parents=True, exist_ok=True)
    with conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,category TEXT DEFAULT '',price INTEGER DEFAULT 0,description TEXT DEFAULT '',image TEXT DEFAULT '',active INTEGER DEFAULT 1)""")
        c.execute("""CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,customer TEXT NOT NULL,phone TEXT NOT NULL,address TEXT DEFAULT '',items TEXT NOT NULL,total INTEGER DEFAULT 0,status TEXT DEFAULT 'Mới',created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        if c.execute("SELECT COUNT(*) FROM products").fetchone()[0]==0:
            seed=[("Camera IP Dahua 8MP","Camera",0,"Liên hệ báo giá","📷"),("Camera IP Dahua 4MP","Camera",0,"Liên hệ báo giá","🎥"),("Camera chụp biển số Dahua","Camera AI",0,"Liên hệ báo giá","🚘"),("Đầu ghi hình IP","Đầu ghi",0,"Liên hệ báo giá","💽"),("Ổ cứng lưu trữ camera","Lưu trữ",0,"Liên hệ báo giá","💾"),("Switch PoE","Thiết bị mạng",0,"Liên hệ báo giá","🌐")]
            c.executemany("INSERT INTO products(name,category,price,description,image) VALUES(?,?,?,?,?)",seed)
init()
class Login(BaseModel): username:str; password:str
class Product(BaseModel): name:str; category:str=""; price:int=0; description:str=""; image:str=""; active:bool=True
class Order(BaseModel): customer:str; phone:str; address:str=""; items:str; total:int=0

def admin(authorization: Optional[str]):
    if not authorization or not authorization.startswith("Bearer ") or authorization[7:] not in TOKENS: raise HTTPException(401,"Cần đăng nhập quản trị")
@app.get("/api/health")
def health(): return {"status":"ok","service":"VTAN"}
@app.get("/api/products")
def products():
    with conn() as c: return [dict(x) for x in c.execute("SELECT * FROM products WHERE active=1 ORDER BY id DESC")]
@app.post("/api/orders")
def create_order(o:Order):
    if not o.customer.strip() or not o.phone.strip(): raise HTTPException(400,"Vui lòng nhập tên và số điện thoại")
    with conn() as c:
        cur=c.execute("INSERT INTO orders(customer,phone,address,items,total) VALUES(?,?,?,?,?)",(o.customer,o.phone,o.address,o.items,o.total)); return {"ok":True,"order_id":cur.lastrowid}
@app.post("/api/admin/login")
def login(x:Login):
    if not (hmac.compare_digest(x.username,ADMIN_USER) and hmac.compare_digest(x.password,ADMIN_PASS)): raise HTTPException(401,"Sai tài khoản hoặc mật khẩu")
    token=secrets.token_urlsafe(32); TOKENS.add(token); return {"token":token}
@app.get("/api/admin/products")
def admin_products(authorization:Optional[str]=Header(None)):
    admin(authorization)
    with conn() as c: return [dict(x) for x in c.execute("SELECT * FROM products ORDER BY id DESC")]
@app.post("/api/admin/products")
def add_product(p:Product,authorization:Optional[str]=Header(None)):
    admin(authorization)
    with conn() as c:
        cur=c.execute("INSERT INTO products(name,category,price,description,image,active) VALUES(?,?,?,?,?,?)",(p.name,p.category,p.price,p.description,p.image,int(p.active))); return {"id":cur.lastrowid}
@app.put("/api/admin/products/{pid}")
def edit_product(pid:int,p:Product,authorization:Optional[str]=Header(None)):
    admin(authorization)
    with conn() as c:
        cur=c.execute("UPDATE products SET name=?,category=?,price=?,description=?,image=?,active=? WHERE id=?",(p.name,p.category,p.price,p.description,p.image,int(p.active),pid))
        if not cur.rowcount: raise HTTPException(404,"Không tìm thấy sản phẩm")
    return {"ok":True}
@app.delete("/api/admin/products/{pid}")
def delete_product(pid:int,authorization:Optional[str]=Header(None)):
    admin(authorization)
    with conn() as c: c.execute("DELETE FROM products WHERE id=?",(pid,))
    return {"ok":True}
@app.get("/api/admin/orders")
def admin_orders(authorization:Optional[str]=Header(None)):
    admin(authorization)
    with conn() as c: return [dict(x) for x in c.execute("SELECT * FROM orders ORDER BY id DESC")]
@app.patch("/api/admin/orders/{oid}")
def order_status(oid:int,status:str,authorization:Optional[str]=Header(None)):
    admin(authorization)
    if status not in ["Mới","Đang xử lý","Hoàn thành","Đã hủy"]: raise HTTPException(400,"Trạng thái không hợp lệ")
    with conn() as c: c.execute("UPDATE orders SET status=? WHERE id=?",(status,oid))
    return {"ok":True}
@app.get("/",response_class=HTMLResponse)
def home():
    f=ROOT/"index.html"
    if not f.exists(): return "<h1>VTAN</h1>"
    return f.read_text(encoding="utf-8")
@app.get("/{path:path}")
def static(path:str):
    f=ROOT/path
    if f.is_file() and ROOT in f.resolve().parents: return FileResponse(f)
    raise HTTPException(404,"Not found")
