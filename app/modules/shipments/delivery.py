from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.claims.model import ShipmentTraceEvent
from app.modules.shipments.constants import (
    AT_DESTINATION_STATUS,
    EXTERNAL_REGISTRATION_ORIGIN,
    PAYMENT_CONFIRMED_STATUS,
    QUOTED_STATUS,
    RECEIPT_ISSUED_STATUS,
    REGISTERED_STATUS,
)
from app.modules.shipments.model import DocumentAccess, Shipment


def delivery_candidates(db: Session, shipments: list[Shipment]) -> list[Shipment]:
    from app.modules.quotes.service import calculate_quote_for_shipment

    candidates = [
        row for row in shipments if row.status in {
            REGISTERED_STATUS, QUOTED_STATUS, PAYMENT_CONFIRMED_STATUS,
            RECEIPT_ISSUED_STATUS, AT_DESTINATION_STATUS,
        }
    ]
    if not candidates:
        return []
    ids = [row.id for row in candidates]
    # El cobro en agencia confirma el pre-registro con el usuario de ventanilla.
    agency_paid = set(db.scalars(
        select(ShipmentTraceEvent.shipment_id).where(
            ShipmentTraceEvent.shipment_id.in_(ids),
            ShipmentTraceEvent.event_type == REGISTERED_STATUS,
            ShipmentTraceEvent.actor_user_id.isnot(None),
        )
    ))
    # En ventanilla el pago apunta al envío; en la web se vincula al registrarlo.
    # El vencimiento limita la descarga de documentos, no la vigencia del pago.
    linked_id = func.coalesce(DocumentAccess.shipment_id, DocumentAccess.target_id)
    amounts = db.query(linked_id, DocumentAccess.amount_cents).filter(
        linked_id.in_(ids), DocumentAccess.amount_cents.isnot(None),
    )
    paid = {row.id for row in candidates if row.status == PAYMENT_CONFIRMED_STATUS or (
        row.registration_origin == EXTERNAL_REGISTRATION_ORIGIN and row.id in agency_paid
    )}
    by_id = {row.id: row for row in candidates}
    for shipment_id, cents in amounts:
        if abs(round(calculate_quote_for_shipment(by_id[shipment_id]).total * 100) - cents) <= 1:
            paid.add(shipment_id)
    return [row for row in candidates if row.id in paid]
