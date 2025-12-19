from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import func, select

from app.db import SessionLocal, init_db
from app.models import Customer, CustomerRFM, DailySales, Order


def _segment(days_since_last: int | None, frequency: int, monetary: float) -> str:
    # 简单可解释的规则分层（适合写报告/答辩）
    if frequency <= 0 or days_since_last is None:
        return "新客/未下单"
    if days_since_last <= 30 and frequency >= 5 and monetary >= 1000:
        return "VIP"
    if days_since_last <= 30 and frequency >= 2:
        return "活跃客户"
    if days_since_last <= 90:
        return "潜力客户"
    return "沉睡/流失预警"


def rebuild_warehouse() -> None:
    """
    从业务库（orders/customers）抽取 → 计算指标 → 写入数仓表
    - customer_rfm：客户分层
    - daily_sales：每日销售汇总
    """
    init_db()
    today = date.today()
    db = SessionLocal()
    try:
        # 全量重算：课程项目足够；后续可扩展增量更新/拉链表
        db.query(CustomerRFM).delete()
        db.query(DailySales).delete()
        db.commit()

        customers = db.execute(select(Customer)).scalars().all()
        for c in customers:
            agg = db.execute(
                select(
                    func.max(Order.order_date),
                    func.count(Order.id),
                    func.coalesce(func.sum(Order.amount), 0),
                ).where(Order.customer_id == c.id)
            ).one()
            last_date, freq, money = agg
            last_date = last_date  # date | None
            freq = int(freq or 0)
            monetary = float(money or 0)
            days = (today - last_date).days if last_date else None
            seg = _segment(days, freq, monetary)

            row = CustomerRFM(
                customer_id=c.id,
                last_order_date=last_date,
                days_since_last=days,
                frequency=freq,
                monetary=monetary,
                segment=seg,
                updated_at=datetime.utcnow(),
            )
            db.add(row)
        # 每日销售汇总
        daily_rows = db.execute(
            select(
                Order.order_date,
                func.count(Order.id),
                func.coalesce(func.sum(Order.amount), 0),
            ).group_by(Order.order_date)
        ).all()
        for d, cnt, money in daily_rows:
            db.add(
                DailySales(
                    day=d,
                    order_count=int(cnt or 0),
                    amount_sum=float(money or 0),
                    updated_at=datetime.utcnow(),
                )
            )
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    rebuild_warehouse()
    print("Warehouse rebuilt.")


# 兼容旧入口
def rebuild_rfm() -> None:
    rebuild_warehouse()


