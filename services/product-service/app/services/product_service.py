import re
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.product import Category, Product
from app.repositories.product_repository import CategoryRepository, ProductRepository
from app.schemas.product import CategoryCreate, ProductCreate, ProductResponse, ProductUpdate
from shared.contracts import ConflictError, NotFoundError, PaginatedResponse


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "item"


class ProductService:
    def __init__(
        self,
        category_repo: CategoryRepository | None = None,
        product_repo: ProductRepository | None = None,
    ) -> None:
        self.category_repo = category_repo or CategoryRepository()
        self.product_repo = product_repo or ProductRepository()

    def list_categories(self, db: Session) -> list[Category]:
        return self.category_repo.list_active(db)

    def create_category(self, db: Session, data: CategoryCreate) -> Category:
        slug = _slugify(data.slug or data.name)
        if self.category_repo.get_by_name_or_slug(db, data.name, slug):
            raise ConflictError("Category with this name or slug already exists")
        category = Category(name=data.name, slug=slug, description=data.description)
        return self.category_repo.create(db, category)

    def list_products(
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
    ) -> PaginatedResponse[ProductResponse]:
        items, total = self.product_repo.list_filtered(
            db,
            q=q,
            category_id=category_id,
            min_price=min_price,
            max_price=max_price,
            is_available=is_available,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        return PaginatedResponse.create(
            items=[ProductResponse.model_validate(p) for p in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_product(self, db: Session, product_id: str) -> Product:
        product = self.product_repo.get_by_id(db, product_id)
        if not product:
            raise NotFoundError("Product not found")
        return product

    def create_product(self, db: Session, data: ProductCreate) -> Product:
        if not self.category_repo.get_by_id(db, data.category_id):
            raise NotFoundError("Category not found")
        slug = _slugify(data.slug or f"{data.name}-{data.sku}")
        if self.product_repo.get_by_sku_or_slug(db, data.sku, slug):
            raise ConflictError("Product with this SKU or slug already exists")
        product = Product(
            sku=data.sku,
            name=data.name,
            slug=slug,
            description=data.description,
            price=data.price,
            currency=data.currency.upper(),
            category_id=data.category_id,
            image_url=data.image_url,
            is_available=data.is_available,
        )
        return self.product_repo.create(db, product)

    def update_product(self, db: Session, product_id: str, data: ProductUpdate) -> Product:
        product = self.get_product(db, product_id)
        if data.category_id and not self.category_repo.get_by_id(db, data.category_id):
            raise NotFoundError("Category not found")
        updates = data.model_dump(exclude_unset=True)
        for field, value in updates.items():
            if field == "currency" and value:
                value = value.upper()
            setattr(product, field, value)
        return self.product_repo.update(db, product)

    def delete_product(self, db: Session, product_id: str) -> None:
        product = self.get_product(db, product_id)
        product.is_deleted = True
        product.is_available = False
        self.product_repo.update(db, product)
