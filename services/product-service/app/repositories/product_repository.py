from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.product import Category, Product


class CategoryRepository:
    def list_active(self, db: Session) -> list[Category]:
        stmt = (
            select(Category)
            .where(Category.is_deleted.is_(False), Category.is_active.is_(True))
            .order_by(Category.name.asc())
        )
        return list(db.scalars(stmt).all())

    def get_by_id(self, db: Session, category_id: str) -> Category | None:
        stmt = select(Category).where(Category.id == category_id, Category.is_deleted.is_(False))
        return db.scalar(stmt)

    def get_by_name_or_slug(self, db: Session, name: str, slug: str) -> Category | None:
        stmt = select(Category).where(
            or_(Category.name == name, Category.slug == slug),
            Category.is_deleted.is_(False),
        )
        return db.scalar(stmt)

    def create(self, db: Session, category: Category) -> Category:
        db.add(category)
        db.commit()
        db.refresh(category)
        return category


class ProductRepository:
    def get_by_id(self, db: Session, product_id: str) -> Product | None:
        stmt = (
            select(Product)
            .options(joinedload(Product.category))
            .where(Product.id == product_id, Product.is_deleted.is_(False))
        )
        return db.scalar(stmt)

    def get_by_sku_or_slug(self, db: Session, sku: str, slug: str) -> Product | None:
        stmt = select(Product).where(
            or_(Product.sku == sku, Product.slug == slug),
            Product.is_deleted.is_(False),
        )
        return db.scalar(stmt)

    def list_filtered(
        self,
        db: Session,
        *,
        q: str | None = None,
        category_id: str | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        is_available: bool | None = None,
        sort: str = "newest",
        page: int = 1,
        page_size: int = 12,
    ) -> tuple[list[Product], int]:
        filters = [Product.is_deleted.is_(False)]
        if q:
            pattern = f"%{q.strip()}%"
            filters.append(or_(Product.name.ilike(pattern), Product.description.ilike(pattern)))
        if category_id:
            filters.append(Product.category_id == category_id)
        if min_price is not None:
            filters.append(Product.price >= min_price)
        if max_price is not None:
            filters.append(Product.price <= max_price)
        if is_available is not None:
            filters.append(Product.is_available.is_(is_available))

        count_stmt = select(func.count(Product.id)).where(*filters)
        total = db.scalar(count_stmt) or 0

        order_map = {
            "price_asc": Product.price.asc(),
            "price_desc": Product.price.desc(),
            "name_asc": Product.name.asc(),
            "newest": Product.created_at.desc(),
        }
        order_col = order_map.get(sort, Product.created_at.desc())

        stmt = (
            select(Product)
            .options(joinedload(Product.category))
            .where(*filters)
            .order_by(order_col)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        return items, total

    def create(self, db: Session, product: Product) -> Product:
        db.add(product)
        db.commit()
        return self.get_by_id(db, product.id) or product

    def update(self, db: Session, product: Product) -> Product:
        db.add(product)
        db.commit()
        return self.get_by_id(db, product.id) or product
