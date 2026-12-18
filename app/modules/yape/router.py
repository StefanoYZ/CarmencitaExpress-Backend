from fastapi import APIRouter, Body, Depends, Header, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.integration_settings.service import mercadopago_flow_enabled
from app.modules.measurement_logs.service import (
    ensure_boleta_log_after_payment,
    finish_service_phase,
    resolve_user_from_authorization,
)
from app.modules.shipments.document_access import attach_payment_access
from app.modules.shipments.service import get_shipment
from app.modules.shipments.tracing import append_shipment_trace_event
from app.modules.charge_logs.service import (
    FAILED_RESULT,
    YAPE_MODALITY,
    extract_user_from_authorization_header,
    extract_user_from_payload,
    infer_yape_payment_result,
    register_charge_log,
    start_charge_measurement,
)
from .service import procesar_pago_yape, simular_pago_yape

router = APIRouter(prefix="/yape", tags=["Yape"])

@router.post("/process-payment")
def process_yape_payment(
    response: Response,
    data: dict = Body(...),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    started_at, perf_start = start_charge_measurement()
    user = (
        extract_user_from_payload(data)
        or extract_user_from_authorization_header(authorization)
    )
    authenticated_user = resolve_user_from_authorization(db, authorization)

    try:
        simulated = not mercadopago_flow_enabled(db)
        if simulated:
            response.headers["X-Payment-Simulated"] = "true"
        result = simular_pago_yape(data) if simulated else procesar_pago_yape(data)
    except Exception as error:
        register_charge_log(
            db,
            started_at=started_at,
            perf_start=perf_start,
            user=user,
            result=FAILED_RESULT,
            modality=YAPE_MODALITY,
        )
        raise HTTPException(
            status_code=502,
            detail="No pudimos confirmar el pago. Revisa tus movimientos en Yape antes de volver a pagar.",
        ) from error

    register_charge_log(
        db,
        started_at=started_at,
        perf_start=perf_start,
        user=user,
        result=infer_yape_payment_result(result),
        modality=YAPE_MODALITY,
    )
    if str(result.get("status") or "").lower() == "approved" and data.get("encomienda_id"):
        shipment_id = int(data["encomienda_id"])
        payment_id = int(result["id"]) if result.get("id") else None
        try:
            finish_service_phase(
                db, "registro", encomienda_id=shipment_id, pago_id=payment_id,
                usuario_id=authenticated_user.id if authenticated_user else None,
            )
        except (LookupError, ValueError):
            pass
        shipment = get_shipment(db, shipment_id)
        if shipment is not None:
            append_shipment_trace_event(
                db,
                shipment,
                event_type="PAGO_APROBADO",
                description="Pago de prueba con Yape. No hubo cobro." if simulated else "Pago con Yape aprobado.",
                actor=authenticated_user,
                source="INTERNO" if authenticated_user else "PUBLIC_WEB",
                visible_to_customer=True,
            )
            db.commit()
        ensure_boleta_log_after_payment(
            db,
            encomienda_id=shipment_id,
            pago_id=payment_id,
            usuario=user,
        )
    attach_payment_access(db, result, data, yape=True)
    return result
