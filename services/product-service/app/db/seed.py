"""Development seed script for Product Service."""

from decimal import Decimal

from app.core.dependencies import db_manager
from app.models.product import Base, Category, Product


def seed() -> None:
    Base.metadata.create_all(bind=db_manager.primary_engine)
    db = db_manager.WriteSessionLocal()
    try:
        if db.query(Category).count() > 0:
            return
        electronics = Category(name="Electronics", slug="electronics", description="Devices & accessories")
        home = Category(name="Home Office", slug="home-office", description="Workspace essentials")
        db.add_all([electronics, home])
        db.flush()

        products = [
            Product(
                id="11111111-1111-4111-8111-111111111101",
                sku="KB-MECH-01",
                name="Mechanical Keyboard Pro",
                slug="mechanical-keyboard-pro",
                description="Hot-swappable wireless mechanical keyboard with aluminum frame.",
                price=Decimal("129.99"),
                category_id=electronics.id,
                image_url="https://images.unsplash.com/photo-1587829741301-dc798b83add3?w=600",
                is_available=True,
            ),
            Product(
                id="11111111-1111-4111-8111-111111111102",
                sku="MS-ERGO-02",
                name="Ergonomic Wireless Mouse",
                slug="ergonomic-wireless-mouse",
                description="Precision sensor mouse designed for all-day engineering work.",
                price=Decimal("79.50"),
                category_id=electronics.id,
                image_url="https://images.unsplash.com/photo-1527864550417-7fd91fc51a46?w=600",
                is_available=True,
            ),
            Product(
                id="11111111-1111-4111-8111-111111111103",
                sku="DK-STAND-03",
                name="Adjustable Monitor Riser",
                slug="adjustable-monitor-riser",
                description="Solid walnut desk shelf with cable management channel.",
                price=Decimal("89.00"),
                category_id=home.id,
                image_url="https://images.unsplash.com/photo-1593642632559-0c6d3fc62b89?w=600",
                is_available=True,
            ),
        ]
        db.add_all(products)
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed()
    print("Seeded product_db successfully.")
