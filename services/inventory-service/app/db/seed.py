"""Development seed script for Inventory Service."""

from app.core.dependencies import db_manager
from app.models.inventory import Base, InventoryItem


def seed() -> None:
    Base.metadata.create_all(bind=db_manager.primary_engine)
    db = db_manager.WriteSessionLocal()
    try:
        if db.query(InventoryItem).count() > 0:
            return
        db.add_all(
            [
                InventoryItem(
                    product_id="11111111-1111-4111-8111-111111111101",
                    sku="KB-MECH-01",
                    total_quantity=50,
                    reserved_quantity=0,
                ),
                InventoryItem(
                    product_id="11111111-1111-4111-8111-111111111102",
                    sku="MS-ERGO-02",
                    total_quantity=40,
                    reserved_quantity=0,
                ),
                InventoryItem(
                    product_id="11111111-1111-4111-8111-111111111103",
                    sku="DK-STAND-03",
                    total_quantity=25,
                    reserved_quantity=0,
                ),
            ]
        )
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed()
    print("Seeded inventory_db successfully.")
