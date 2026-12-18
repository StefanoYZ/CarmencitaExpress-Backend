import pytest

from app.modules.shipments.model import DocumentAccess
from app.modules.sunat.model import ElectronicReceipt


@pytest.fixture(autouse=True)
def simulated_gateways(monkeypatch):
    for module in ("payments", "yape"):
        monkeypatch.setattr(f"app.modules.{module}.router.mercadopago_flow_enabled", lambda db: False)
    monkeypatch.setattr("app.modules.sunat.service.lycet_flow_enabled", lambda db: False)


def test_public_yape_documents(api_client, db_session, valid_shipment_payload):
    url = "/api/v1/encomiendas"
    pay = api_client.post("/api/v1/yape/process-payment", json={
        "amount": 43.05, "phone_number": "111111111", "otp": "123456",
    })
    assert pay.headers["X-Payment-Simulated"] == "true"
    headers = {"X-Document-Token": pay.json()["document_token"]}
    created = api_client.post(f"{url}/registro-publico", json=valid_shipment_payload, headers=headers)
    assert created.status_code == 201
    shipment_id = created.json()["id"]
    assert api_client.post(f"{url}/registro-publico", json=valid_shipment_payload, headers=headers).status_code == 403
    for kind in ("etiqueta", "boleta", "boleta"):
        path = f"{url}/{shipment_id}/documentos/{kind}/pdf"
        assert api_client.post(path).status_code == 403
        assert api_client.post(path.replace(f"/{shipment_id}/", "/999/"), headers=headers).status_code == 403
        pdf = api_client.post(path, headers=headers)
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert db_session.query(ElectronicReceipt).count() == 1
    db_session.query(DocumentAccess).update({"expires_at": 0})
    db_session.commit()
    assert api_client.post(path, headers=headers).status_code == 403


def test_public_card_preregistration(api_client, valid_shipment_payload):
    url = "/api/v1/encomiendas"
    pre = api_client.post(f"{url}/pre-registro", json=valid_shipment_payload).json()
    path = f"{url}/{pre['id']}"
    payload = {"transaction_amount": 43.05, "encomienda_id": pre["id"]}
    payment = "/api/v1/payments/process-payment"
    assert "document_token" not in api_client.post(payment, json=payload).json()
    pay = api_client.post(payment, json={**payload, "cardholder_name": "APRO"})
    assert pay.headers["X-Payment-Simulated"] == "true"
    headers = {"X-Document-Token": pay.json()["document_token"]}
    assert api_client.post(f"{path}/confirmar-publico", headers=headers).status_code == 403
    headers["X-Registration-Token"] = pre["registration_token"]
    assert api_client.post(f"{path}/confirmar-publico", headers=headers).status_code == 200
    assert api_client.post(f"{path}/documentos/etiqueta/pdf", headers=headers).content.startswith(b"%PDF")


def test_smaller_payment_cannot_issue_receipt(api_client, db_session, valid_shipment_payload):
    pay = api_client.post("/api/v1/payments/process-payment", json={
        "transaction_amount": 1, "cardholder_name": "APRO",
    })
    headers = {"X-Document-Token": pay.json()["document_token"]}
    url = "/api/v1/encomiendas"
    shipment = api_client.post(f"{url}/registro-publico", json=valid_shipment_payload, headers=headers).json()
    pdf = api_client.post(f"{url}/{shipment['id']}/documentos/boleta/pdf", headers=headers)
    assert pdf.status_code == 409
    assert not db_session.query(ElectronicReceipt).count()
