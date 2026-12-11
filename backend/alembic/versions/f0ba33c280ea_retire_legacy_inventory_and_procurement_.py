"""retire legacy inventory and procurement tables

Revision ID: f0ba33c280ea
Revises: 32a299a69d71
Create Date: 2026-12-06 18:16:38.088379
"""

from typing import Sequence, Union

from alembic import op


revision: str = "f0ba33c280ea"
down_revision: Union[str, Sequence[str], None] = "32a299a69d71"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Remove retired inventory and procurement tables."""

    # Verified child-before-parent dependency order. No CASCADE.
    op.drop_table("inventory_balances")
    op.drop_table("procurement_alert_deliveries")
    op.drop_table("procurement_alert_preferences")
    op.drop_table("procurement_approval_evidence")
    op.drop_table("supplier_bill_match_results")
    op.drop_table("supplier_credit_settlements")
    op.drop_table("supplier_debit_note_line_items")
    op.drop_table("supplier_payment_allocations")
    op.drop_table("work_order_material_shortage_allowances")
    op.drop_table("procurement_document_versions")
    op.drop_table("supplier_bill_line_items")
    op.drop_table("supplier_debit_notes")
    op.drop_table("supplier_return_line_items")
    op.drop_table("supplier_payments")
    op.drop_table("procurement_documents")
    op.drop_table("supplier_bills")
    op.drop_table("goods_receipt_line_items")
    op.drop_table("supplier_returns")
    op.drop_table("inventory_movements")
    op.drop_table("purchase_order_line_items")
    op.drop_table("goods_receipts")
    op.drop_table("inventory_reservations")
    op.drop_table("purchase_requisition_line_items")
    op.drop_table("purchase_orders")
    op.drop_table("work_order_material_requirements")
    op.drop_table("purchase_requisitions")
    op.drop_table("inventory_items")
    op.drop_table("inventory_locations")
    op.drop_table("suppliers")


def downgrade() -> None:
    """This retirement is intentionally irreversible."""

    raise RuntimeError(
        "This migration is intentionally irreversible. "
        "Restore the pre-retirement database snapshot to recover these tables."
    )
