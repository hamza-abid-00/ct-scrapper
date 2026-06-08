"""Add asin_com / asin_ca / product_type, drop old asin column.

Also reformats existing SKUs to the canonical ``XXX-XXXX-X`` form so legacy
rows merge cleanly with newly-scraped records.

Revision ID: 20260521_0002
Revises: 20260514_0001
Create Date: 2026-05-21
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20260521_0002"
down_revision: Union[str, None] = "20260514_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- New ASIN columns -------------------------------------------------
    op.add_column("products", sa.Column("asin_com", sa.String(32), nullable=True))
    op.add_column("products", sa.Column("asin_ca", sa.String(32), nullable=True))
    op.create_index("ix_products_asin_com", "products", ["asin_com"])
    op.create_index("ix_products_asin_ca", "products", ["asin_ca"])

    # Migrate any existing values from `asin` into `asin_com` (the default
    # marketplace going forward — users can fill in `.ca` as they screen).
    op.execute("UPDATE products SET asin_com = asin WHERE asin IS NOT NULL")

    op.drop_index("ix_products_asin", table_name="products")
    op.drop_column("products", "asin")

    # --- Product type -----------------------------------------------------
    op.add_column(
        "products",
        sa.Column(
            "product_type",
            sa.String(16),
            nullable=False,
            server_default="regular",
        ),
    )
    op.create_index("ix_products_product_type", "products", ["product_type"])

    # --- SKU reformat -----------------------------------------------------
    # Convert any legacy 8-char raw SKUs (e.g. ``0376236P``) to the canonical
    # display form ``037-6236-P``. Rows already containing a dash are left
    # untouched.
    op.execute(
        """
        UPDATE products
        SET sku = concat(
            substr(sku, 1, 3), '-', substr(sku, 4, 4), '-', substr(sku, 8, 1)
        )
        WHERE length(sku) = 8 AND position('-' IN sku) = 0
        """
    )


def downgrade() -> None:
    op.drop_index("ix_products_product_type", table_name="products")
    op.drop_column("products", "product_type")

    op.add_column("products", sa.Column("asin", sa.String(32), nullable=True))
    op.execute("UPDATE products SET asin = asin_com WHERE asin_com IS NOT NULL")
    op.create_index("ix_products_asin", "products", ["asin"])

    op.drop_index("ix_products_asin_ca", table_name="products")
    op.drop_index("ix_products_asin_com", table_name="products")
    op.drop_column("products", "asin_ca")
    op.drop_column("products", "asin_com")
