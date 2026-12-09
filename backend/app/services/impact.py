from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.entities import Disruption, Material, ProductionOrder


def calculate_impact(db: Session, disruption_id: int) -> dict:
    disruption = db.get(Disruption, disruption_id)
    if not disruption:
        raise ValueError("Disruption not found")

    orders = db.scalars(
        select(ProductionOrder).where(ProductionOrder.disruption_id == disruption_id).order_by(ProductionOrder.deadline)
    ).all()

    part_codes = sorted({o.part_code for o in orders})
    materials = db.scalars(select(Material).where(Material.part_code.in_(part_codes))).all() if part_codes else []
    inventory = {m.part_code: int(m.available_qty) for m in materials}

    required_by_part: dict[str, int] = {}
    for order in orders:
        required_by_part[order.part_code] = required_by_part.get(order.part_code, 0) + int(order.quantity_required)

    shortage_by_part = {
        code: max(required_by_part.get(code, 0) - inventory.get(code, 0), 0)
        for code in part_codes
    }
    total_required = sum(required_by_part.values())
    total_available = sum(inventory.get(code, 0) for code in part_codes)
    shortage = sum(shortage_by_part.values())

    return {
        "disruption_id": disruption.id,
        "order_number": disruption.order_number,
        "predicted_delay_days": disruption.predicted_delay_days,
        "affected_orders": [
            {
                "id": o.id,
                "order_number": o.order_number,
                "part_code": o.part_code,
                "quantity_required": o.quantity_required,
                "deadline": o.deadline.isoformat(),
                "priority": o.priority,
            }
            for o in orders
        ],
        "affected_order_count": len(orders),
        "total_required": total_required,
        "available_inventory": total_available,
        "shortage": shortage,
        "part_codes": part_codes,
        "inventory_by_part": inventory,
        "required_by_part": required_by_part,
        "shortage_by_part": shortage_by_part,
    }
