import hashlib
import secrets
import time
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.modules.shipments.model import DocumentAccess


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue_access(db, *, target_id=None, cents=None, payment_ref=None):
    token = secrets.token_urlsafe(32)
    db.add(DocumentAccess(
        digest=_digest(token), expires_at=int(time.time()) + 3600,
        target_id=target_id, amount_cents=cents, payment_ref=payment_ref,
    ))
    db.commit()
    return token


def attach_payment_access(db, result, request, *, yape=False):
    status = result.get("status" if yape else "payment_status")
    if status != "approved":
        return
    payment = result.get("data" if yape else "response") or {}
    if payment.get("currency_id", "PEN") != "PEN":
        return
    amount = payment.get("transaction_amount", request.get("amount" if yape else "transaction_amount"))
    try:
        cents = Decimal(str(amount)) * 100
        if not cents.is_finite() or not 0 < cents <= 2147483647 or cents != int(cents):
            return
        result["document_token"] = issue_access(
            db, target_id=int(request["encomienda_id"]) if request.get("encomienda_id") else None,
            cents=int(cents), payment_ref=str(result["id"]) if result.get("id") else None,
        )
    except (InvalidOperation, ValueError, TypeError):
        return
    except IntegrityError:
        # Una respuesta repetida del proveedor no autoriza otro envío.
        db.rollback()


def check_access(db, token, *, target_id=None, shipment_id=None, paid=True):
    access = db.query(DocumentAccess).filter(
        DocumentAccess.digest == _digest(token or ""),
        DocumentAccess.expires_at > int(time.time()),
        DocumentAccess.shipment_id == shipment_id,
    ).with_for_update().first()
    if (not access or (access.amount_cents is not None) != paid
            or (shipment_id is None and access.target_id != target_id)):
        raise HTTPException(403, "El acceso a los documentos no es válido o ha vencido. Contacta con la agencia.")
    return access
