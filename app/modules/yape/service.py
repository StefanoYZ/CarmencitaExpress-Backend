import mercadopago

from app.core.config import MERCADOPAGO_ACCESS_TOKEN
from app.modules.payments.service import simulate_payment


def _get_sdk():
    if not MERCADOPAGO_ACCESS_TOKEN:
        raise ValueError("El pago en línea no está disponible. Consulta con la agencia.")
    return mercadopago.SDK(MERCADOPAGO_ACCESS_TOKEN)


def procesar_pago_yape(data: dict):
    token = data.get("token")
    amount = data.get("amount")
    email = data.get("email", "test@test.com")

    if not token:
        return {"status": "error", "message": "Genera un código de aprobación en Yape para continuar."}

    payment_data = {
        "transaction_amount": float(amount),
        "token": token,
        "description": "Pago con Yape - Carmencita Express",
        "installments": 1,
        "payment_method_id": "yape",
        "payer": {
            "email": email
        }
    }

    payment_response = _get_sdk().payment().create(payment_data)
    payment = payment_response.get("response", {})

    return {
        "status": payment.get("status"),
        "status_detail": payment.get("status_detail"),
        "id": payment.get("id"),
        "payment_method_id": payment.get("payment_method_id"),
        "data": payment
    }


def simular_pago_yape(data: dict) -> dict:
    approved = (
        str(data.get("phone_number") or "").strip() == "111111111"
        and str(data.get("otp") or "").strip() == "123456"
    )
    result = simulate_payment(
        {"cardholder_name": "APRO" if approved else "OTHE"},
        payment_method_id="yape",
    )
    return {
        "status": result["payment_status"],
        "status_detail": result["status_detail"],
        "id": None,
        "payment_method_id": "yape",
        "data": result["response"],
    }
