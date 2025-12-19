from __future__ import annotations

from datetime import date, datetime

import csv
import io
import os
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import StreamingResponse
from starlette.staticfiles import StaticFiles

from app.db import init_db
from app.deps import get_db
from app.models import Customer, CustomerRFM, DailySales, Order, PitchTemplate, Product, ShopPage
from app.settings import APP_SECRET

app = FastAPI(title="微商客户分层 & 订单管理系统")
app.add_middleware(SessionMiddleware, secret_key=APP_SECRET)

templates = Jinja2Templates(directory="app/templates")

STATIC_DIR = os.path.join("data", "static")
UPLOAD_DIR = os.path.join(STATIC_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
def _startup() -> None:
    init_db()


def _admin_required(request: Request) -> RedirectResponse | None:
    if not request.session.get("is_admin"):
        return RedirectResponse(url="/admin/login", status_code=303)
    return None


@app.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    products = db.execute(select(Product).where(Product.is_active == True).order_by(Product.id.desc())).scalars().all()
    shop = db.execute(select(ShopPage).order_by(ShopPage.id.asc()).limit(1)).scalars().first()
    if shop is None:
        shop = ShopPage()
        db.add(shop)
        db.commit()
    cards = []
    for p in products:
        urls = [u.strip() for u in (p.image_urls or "").splitlines() if u.strip()]
        cards.append({"p": p, "cover": (urls[0] if urls else "")})
    return templates.TemplateResponse(
        "public/index.html",
        {"request": request, "products": products, "shop": shop, "cards": cards},
    )


@app.get("/p/{product_id}", response_class=HTMLResponse)
def product_detail(product_id: int, request: Request, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product or not product.is_active:
        return templates.TemplateResponse("public/not_found.html", {"request": request}, status_code=404)
    image_urls = [u.strip() for u in (product.image_urls or "").splitlines() if u.strip()]
    return templates.TemplateResponse(
        "public/product.html",
        {"request": request, "product": product, "image_urls": image_urls},
    )


@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request, db: Session = Depends(get_db)):
    guard = _admin_required(request)
    if guard:
        return guard

    today = date.today()
    total_orders = db.execute(select(func.count(Order.id))).scalar_one()
    total_amount = db.execute(select(func.coalesce(func.sum(Order.amount), 0))).scalar_one()
    today_amount = db.execute(select(func.coalesce(func.sum(Order.amount), 0)).where(Order.order_date == today)).scalar_one()
    customers = db.execute(select(func.count(Customer.id))).scalar_one()
    last7 = (
        db.execute(select(DailySales).order_by(DailySales.day.desc()).limit(7))
        .scalars()
        .all()
    )
    return templates.TemplateResponse(
        "admin/dashboard.html",
        {
            "request": request,
            "today": today,
            "total_orders": total_orders,
            "total_amount": float(total_amount or 0),
            "today_amount": float(today_amount or 0),
            "customers": customers,
            "last7": last7,
        },
    )


@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(request: Request):
    return templates.TemplateResponse("admin/login.html", {"request": request, "error": ""})


@app.post("/admin/login")
def admin_login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    from app.settings import ADMIN_PASSWORD, ADMIN_USERNAME

    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        request.session["is_admin"] = True
        request.session["login_at"] = datetime.utcnow().isoformat()
        return RedirectResponse(url="/admin", status_code=303)
    return templates.TemplateResponse(
        "admin/login.html",
        {"request": request, "error": "账号或密码错误"},
        status_code=401,
    )


@app.get("/admin/logout")
def admin_logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/", status_code=303)


@app.get("/admin/products", response_class=HTMLResponse)
def admin_products(request: Request, db: Session = Depends(get_db)):
    guard = _admin_required(request)
    if guard:
        return guard
    products = db.execute(select(Product).order_by(Product.id.desc())).scalars().all()
    return templates.TemplateResponse("admin/products.html", {"request": request, "products": products})


@app.post("/admin/products/create")
def admin_product_create(
    request: Request,
    name: str = Form(...),
    price: float = Form(0),
    tag: str = Form(""),
    short_desc: str = Form(""),
    detail: str = Form(""),
    image_urls: str = Form(""),
    image_files: list[UploadFile] = File(default_factory=list),
    is_active: str = Form("on"),
    db: Session = Depends(get_db),
):
    guard = _admin_required(request)
    if guard:
        return guard

    saved_urls: list[str] = []
    for f in image_files:
        if not f.filename:
            continue
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in [".jpg", ".jpeg", ".png", ".webp", ".gif"]:
            continue
        new_name = f"{uuid4().hex}{ext}"
        dst = os.path.join(UPLOAD_DIR, new_name)
        with open(dst, "wb") as out:
            out.write(f.file.read())
        saved_urls.append(f"/static/uploads/{new_name}")

    p = Product(
        name=name.strip(),
        price=price,
        tag=tag.strip(),
        short_desc=short_desc.strip(),
        detail=detail.strip(),
        image_urls="\n".join([*saved_urls, *[u.strip() for u in image_urls.splitlines() if u.strip()]]).strip(),
        is_active=(is_active == "on"),
    )
    db.add(p)
    db.commit()
    return RedirectResponse(url="/admin/products", status_code=303)


@app.post("/admin/products/{product_id}/toggle")
def admin_product_toggle(product_id: int, request: Request, db: Session = Depends(get_db)):
    guard = _admin_required(request)
    if guard:
        return guard
    p = db.get(Product, product_id)
    if p:
        p.is_active = not p.is_active
        db.commit()
    return RedirectResponse(url="/admin/products", status_code=303)


@app.get("/admin/products/{product_id}", response_class=HTMLResponse)
def admin_product_edit_page(product_id: int, request: Request, db: Session = Depends(get_db)):
    guard = _admin_required(request)
    if guard:
        return guard
    p = db.get(Product, product_id)
    if not p:
        return RedirectResponse(url="/admin/products", status_code=303)
    urls = [u.strip() for u in (p.image_urls or "").splitlines() if u.strip()]
    return templates.TemplateResponse("admin/product_edit.html", {"request": request, "p": p, "urls": urls})


@app.post("/admin/products/{product_id}/save")
def admin_product_save(
    product_id: int,
    request: Request,
    name: str = Form(...),
    tag: str = Form(""),
    price: float = Form(0),
    short_desc: str = Form(""),
    detail: str = Form(""),
    image_urls: str = Form(""),
    is_active: str = Form("on"),
    db: Session = Depends(get_db),
):
    guard = _admin_required(request)
    if guard:
        return guard
    p = db.get(Product, product_id)
    if not p:
        return RedirectResponse(url="/admin/products", status_code=303)
    p.name = name.strip()
    p.tag = tag.strip()
    p.price = price
    p.short_desc = short_desc.strip()
    p.detail = detail.strip()
    p.image_urls = image_urls.strip()
    p.is_active = (is_active == "on")
    db.commit()
    return RedirectResponse(url=f"/admin/products/{product_id}", status_code=303)


@app.post("/admin/products/{product_id}/upload")
def admin_product_upload(
    product_id: int,
    request: Request,
    image_files: list[UploadFile] = File(default_factory=list),
    db: Session = Depends(get_db),
):
    guard = _admin_required(request)
    if guard:
        return guard
    p = db.get(Product, product_id)
    if not p:
        return RedirectResponse(url="/admin/products", status_code=303)

    existing = [u.strip() for u in (p.image_urls or "").splitlines() if u.strip()]
    saved: list[str] = []
    for f in image_files:
        if not f.filename:
            continue
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in [".jpg", ".jpeg", ".png", ".webp", ".gif"]:
            continue
        new_name = f"{uuid4().hex}{ext}"
        dst = os.path.join(UPLOAD_DIR, new_name)
        with open(dst, "wb") as out:
            out.write(f.file.read())
        saved.append(f"/static/uploads/{new_name}")
    # 新图放前面：首页默认取第一张作为封面
    p.image_urls = "\n".join([*saved, *existing]).strip()
    db.commit()
    return RedirectResponse(url=f"/admin/products/{product_id}", status_code=303)


@app.get("/admin/orders", response_class=HTMLResponse)
def admin_orders(
    request: Request,
    q: str = "",
    start: str = "",
    end: str = "",
    db: Session = Depends(get_db),
):
    guard = _admin_required(request)
    if guard:
        return guard

    stmt = (
        select(Order, Customer, Product)
        .join(Customer, Customer.id == Order.customer_id)
        .join(Product, Product.id == Order.product_id)
        .order_by(Order.id.desc())
    )
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            (Customer.name.like(like))
            | (Customer.wechat_id.like(like))
            | (Customer.phone.like(like))
            | (Product.name.like(like))
        )
    if start:
        stmt = stmt.where(Order.order_date >= date.fromisoformat(start))
    if end:
        stmt = stmt.where(Order.order_date <= date.fromisoformat(end))

    rows = db.execute(stmt).all()
    products = db.execute(select(Product).order_by(Product.id.desc())).scalars().all()
    return templates.TemplateResponse(
        "admin/orders.html",
        {
            "request": request,
            "rows": rows,
            "products": products,
            "q": q,
            "start": start,
            "end": end,
        },
    )


@app.get("/admin/orders/export")
def admin_orders_export(
    request: Request,
    q: str = "",
    start: str = "",
    end: str = "",
    db: Session = Depends(get_db),
):
    guard = _admin_required(request)
    if guard:
        return guard

    stmt = (
        select(Order, Customer, Product)
        .join(Customer, Customer.id == Order.customer_id)
        .join(Product, Product.id == Order.product_id)
        .order_by(Order.id.desc())
    )
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            (Customer.name.like(like))
            | (Customer.wechat_id.like(like))
            | (Customer.phone.like(like))
            | (Product.name.like(like))
        )
    if start:
        stmt = stmt.where(Order.order_date >= date.fromisoformat(start))
    if end:
        stmt = stmt.where(Order.order_date <= date.fromisoformat(end))

    rows = db.execute(stmt).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["订单ID", "日期", "客户姓名", "微信号", "电话", "地址", "产品", "数量", "实收金额", "备注"])
    for (o, c, p) in rows:
        w.writerow(
            [
                o.id,
                o.order_date.isoformat(),
                c.name,
                c.wechat_id,
                c.phone,
                c.address,
                p.name,
                o.quantity,
                float(o.amount),
                o.remark,
            ]
        )
    buf.seek(0)

    filename = "orders.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/admin/customers", response_class=HTMLResponse)
def admin_customers(request: Request, q: str = "", db: Session = Depends(get_db)):
    guard = _admin_required(request)
    if guard:
        return guard

    stmt = select(Customer, CustomerRFM).join(CustomerRFM, CustomerRFM.customer_id == Customer.id, isouter=True)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            (Customer.name.like(like))
            | (Customer.wechat_id.like(like))
            | (Customer.phone.like(like))
            | (Customer.address.like(like))
        )
    stmt = stmt.order_by(Customer.id.desc())
    rows = db.execute(stmt).all()
    return templates.TemplateResponse("admin/customers.html", {"request": request, "rows": rows, "q": q})


@app.post("/admin/orders/create")
def admin_order_create(
    request: Request,
    order_date: str = Form(...),
    product_id: int = Form(...),
    quantity: int = Form(1),
    amount: float = Form(...),
    customer_name: str = Form(""),
    wechat_id: str = Form(""),
    phone: str = Form(""),
    address: str = Form(""),
    remark: str = Form(""),
    db: Session = Depends(get_db),
):
    guard = _admin_required(request)
    if guard:
        return guard

    # 先按 wechat_id/phone 找客户；没有就创建
    c = None
    if wechat_id.strip():
        c = db.execute(select(Customer).where(Customer.wechat_id == wechat_id.strip())).scalars().first()
    if c is None and phone.strip():
        c = db.execute(select(Customer).where(Customer.phone == phone.strip())).scalars().first()
    if c is None:
        c = Customer(
            name=customer_name.strip(),
            wechat_id=wechat_id.strip(),
            phone=phone.strip(),
            address=address.strip(),
        )
        db.add(c)
        db.flush()  # 拿到 c.id
    else:
        # 有新信息就补全
        if customer_name.strip() and not c.name:
            c.name = customer_name.strip()
        if address.strip() and not c.address:
            c.address = address.strip()

    o = Order(
        customer_id=c.id,
        product_id=product_id,
        order_date=date.fromisoformat(order_date),
        quantity=max(int(quantity), 1),
        amount=amount,
        remark=remark.strip(),
    )
    db.add(o)
    db.commit()
    return RedirectResponse(url="/admin/orders", status_code=303)


@app.get("/admin/pitches", response_class=HTMLResponse)
def admin_pitches(request: Request, db: Session = Depends(get_db)):
    guard = _admin_required(request)
    if guard:
        return guard
    pitches = db.execute(select(PitchTemplate).order_by(PitchTemplate.id.desc())).scalars().all()
    return templates.TemplateResponse("admin/pitches.html", {"request": request, "pitches": pitches})


@app.post("/admin/pitches/create")
def admin_pitch_create(
    request: Request,
    title: str = Form(...),
    tag: str = Form(""),
    content: str = Form(...),
    db: Session = Depends(get_db),
):
    guard = _admin_required(request)
    if guard:
        return guard
    p = PitchTemplate(title=title.strip(), tag=tag.strip(), content=content.strip())
    db.add(p)
    db.commit()
    return RedirectResponse(url="/admin/pitches", status_code=303)


@app.get("/admin/analytics/rfm", response_class=HTMLResponse)
def admin_rfm(request: Request, db: Session = Depends(get_db)):
    guard = _admin_required(request)
    if guard:
        return guard
    rows = (
        db.execute(
            select(Customer, CustomerRFM)
            .join(CustomerRFM, CustomerRFM.customer_id == Customer.id, isouter=True)
            .order_by(Customer.id.desc())
        )
        .all()
    )
    return templates.TemplateResponse("admin/rfm.html", {"request": request, "rows": rows})


@app.post("/admin/analytics/rfm/rebuild")
def admin_rfm_rebuild(request: Request, db: Session = Depends(get_db)):
    guard = _admin_required(request)
    if guard:
        return guard
    from jobs.build_warehouse import rebuild_rfm

    rebuild_rfm()
    return RedirectResponse(url="/admin/analytics/rfm", status_code=303)


@app.get("/admin/shop", response_class=HTMLResponse)
def admin_shop_page(request: Request, db: Session = Depends(get_db)):
    guard = _admin_required(request)
    if guard:
        return guard
    shop = db.execute(select(ShopPage).order_by(ShopPage.id.asc()).limit(1)).scalars().first()
    if shop is None:
        shop = ShopPage()
        db.add(shop)
        db.commit()
    return templates.TemplateResponse("admin/shop.html", {"request": request, "shop": shop})


@app.post("/admin/shop/save")
def admin_shop_save(
    request: Request,
    shop_name: str = Form("微商小店"),
    announcement: str = Form(""),
    packages: str = Form(""),
    db: Session = Depends(get_db),
):
    guard = _admin_required(request)
    if guard:
        return guard
    shop = db.execute(select(ShopPage).order_by(ShopPage.id.asc()).limit(1)).scalars().first()
    if shop is None:
        shop = ShopPage()
        db.add(shop)
        db.flush()
    shop.shop_name = shop_name.strip() or "微商小店"
    shop.announcement = announcement
    shop.packages = packages
    shop.updated_at = datetime.utcnow()
    db.commit()
    return RedirectResponse(url="/admin/shop", status_code=303)


