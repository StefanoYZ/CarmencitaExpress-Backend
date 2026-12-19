"""Pruebas de caracterización del asistente (CarmiBot).

Cubren el enrutamiento de intenciones y los wizards sin depender del LLM
(en el entorno de test no hay GROQ_API_KEY, así que se usan las respuestas por
reglas). Sirven de red de seguridad para refactorizar el módulo.
"""
import pytest

from app.modules.asistente import service
from app.modules.asistente.schema import ChatRequest, ValidacionCoherenciaRequest


def _chat(db, mensaje, contexto=None):
    return service.process_chat(
        db,
        ChatRequest(mensaje=mensaje, canal="externo", contexto_actual=contexto),
    )


def test_intencion_horarios(db_session):
    resp = _chat(db_session, "¿a qué hora atienden?")
    assert resp.intencion_detectada == "horarios"
    assert "7:30" in resp.respuesta


def test_intencion_sedes(db_session):
    resp = _chat(db_session, "¿dónde están ubicados?")
    assert resp.intencion_detectada == "sedes"
    assert "América Sur" in resp.respuesta


def test_cotizacion_inicia_pidiendo_destino(db_session):
    resp = _chat(db_session, "quiero cotizar un envío")
    assert resp.intencion_detectada == "cotizacion"
    assert "destino" in resp.respuesta.lower()


def test_pre_registro_pide_aceptacion_antes_del_dni(db_session):
    resp = _chat(db_session, "quiero pre-registrar un envío")
    assert resp.intencion_detectada == "pre_registro"
    assert resp.accion_sugerida == "aceptar_aviso_privacidad"
    assert "DNI" not in resp.respuesta
    contexto = {"datos_acumulados": resp.datos_extraidos}
    assert _chat(db_session, "No acepto", contexto).accion_sugerida == "preregistro_cancelado"
    resp = _chat(db_session, "Acepto", contexto)
    assert "DNI del remitente" in resp.respuesta


def test_preregistro_recuerda_destino_despues_del_aviso_y_los_dni(db_session, monkeypatch):
    from app.modules.asistente import wizard

    monkeypatch.setattr(wizard, "_consultar_persona", lambda db, dni: ("Persona Prueba", "9" + dni))
    resp = _chat(db_session, "que tal necesito enviar algo a angasmarca")
    assert resp.accion_sugerida == "aceptar_aviso_privacidad"
    assert resp.datos_extraidos["destino"] == "Angasmarca"
    for mensaje in ("Acepto", "71000001", "71000002"):
        resp = _chat(db_session, mensaje, {"datos_acumulados": resp.datos_extraidos})
        assert resp.datos_extraidos["destino"] == "Angasmarca"
    assert "contenido del paquete" in resp.respuesta
    assert "sedes" not in resp.respuesta
    resp = _chat(db_session, "ropa, 2 kg, 30x20x10, fragilidad baja", {"datos_acumulados": resp.datos_extraidos})
    assert resp.accion_sugerida == "pendiente_confirmacion"
    assert resp.datos_extraidos["descripcion"] == "ropa"
    resp = _chat(db_session, "Mejor a Santa Cruz", {"datos_acumulados": resp.datos_extraidos})
    assert resp.accion_sugerida == "pendiente_confirmacion"
    assert resp.datos_extraidos["destino"] == "Santa Cruz"
    assert resp.datos_extraidos["peso_kg"] == 2


def test_ruta_y_paquete_sin_datos_personales_antes_del_aviso(db_session):
    resp = _chat(db_session, "Necesito mandar mi paquete de libros a Trujillo desde Cachicadán, "
                 "3 kg, mide 40×30×20, fragilidad baja. Mi DNI es 71000001")
    datos = resp.datos_extraidos
    assert (datos["origen"], datos["destino"]) == ("Cachicadan", "Trujillo")
    assert datos["descripcion"] == "libros" and datos["peso_kg"] == 3
    assert datos["alto_cm"] == 20 and datos["fragilidad"] == "BAJA"
    assert "71000001" not in str(datos)
    assert "DNI del remitente" in _chat(db_session, "Acepto", {"datos_acumulados": datos}).respuesta
    assert not _chat(db_session, "Cancelar", {"datos_acumulados": datos}).datos_extraidos


def test_rutas_ambiguas_y_origen_no_se_guardan_como_destino(db_session):
    for ruta in ("desde Shorey", "a Shorey o Angasmarca", "a Shorey y a Angasmarca",
                 "de Trujillo a Trujillo", "de Trujillo a Lima", "a Lima desde Trujillo"):
        resp = _chat(db_session, f"Quiero enviar algo {ruta}")
        assert not resp.datos_extraidos.get("destino")
    resp = _chat(db_session, "Quiero enviar mi paquete a la sede de Santiago   de Chuco")
    assert resp.datos_extraidos["destino"] == "Santiago de Chuco"


def test_saludo_y_reclamos_sin_iniciar_un_envio(db_session):
    assert _chat(db_session, "¡Hola!").intencion_detectada == "saludo"
    assert _chat(db_session, "¿Cómo presento un reclamo?").intencion_detectada == "reclamos"
    assert "No encontré" in _chat(db_session, "Z000000000").respuesta


def test_cotizacion_con_ruta_peso_y_medidas_y_rechazo(db_session):
    resp = _chat(db_session, "Quiero cotizar mi paquete de Trujillo a Shorey de 5 kg, mide 30 x 20 x 10 cm")
    datos = resp.datos_extraidos
    assert datos["destino"] == "Shorey" and datos["peso_kg"] == 5
    assert (datos["largo_cm"], datos["ancho_cm"], datos["alto_cm"]) == (30, 20, 10)
    resp = _chat(db_session, "ropa", {"datos_acumulados": datos})
    resp = _chat(db_session, "baja", {"datos_acumulados": resp.datos_extraidos})
    assert "S/ 26.10" in resp.respuesta
    cambio = _chat(db_session, "Mejor a Angasmarca", {"datos_acumulados": resp.datos_extraidos})
    assert cambio.datos_extraidos["destino"] == "Angasmarca"
    assert "S/ 23.74" in cambio.respuesta
    rechazo = _chat(db_session, "No", {"datos_acumulados": resp.datos_extraidos})
    assert rechazo.accion_sugerida == "cotizacion_cancelada"
    assert not rechazo.datos_extraidos


def test_cotizacion_no_acepta_medidas_invalidas(db_session):
    ctx = {"datos_acumulados": {"_wizard": "cotizacion", "destino": "Shorey", "descripcion": "ropa"}}
    assert "peso_kg" not in _chat(db_session, "-2 kg", ctx).datos_extraidos
    for mensaje in ("5 kg, 500x20x10", "5 kg, -30x20x10"):
        assert "largo_cm" not in _chat(db_session, mensaje, ctx).datos_extraidos


def test_cotizacion_aclara_datos_incoherentes_sin_perder_la_ruta(db_session):
    ctx = {"datos_acumulados": {"_wizard": "cotizacion", "destino": "Angasmarca"}}

    def responder(mensaje):
        resp = _chat(db_session, mensaje, ctx)
        assert resp.datos_extraidos["destino"] == "Angasmarca"
        ctx["datos_acumulados"] = resp.datos_extraidos
        return resp

    for texto in ("asdasdasd", "12345", "no sé", "una caja", "confirmar"):
        assert "descripcion" not in responder(texto).datos_extraidos
    responder("repuestos de auto")
    for texto in ("- 4 kg", "0 kg", "6000 kg", "2 kg o 3 kg", "2 o 3 kg", "500 gramos", "40 cm"):
        assert "peso_kg" not in responder(texto).datos_extraidos, texto
    assert responder("2,5 kg").datos_extraidos["peso_kg"] == 2.5
    for texto in ("- 30x20x10", "10x20x30x40", "10x20x30 m", "10 20 30 40", "20x0x5", "10x20"):
        assert "largo_cm" not in responder(texto).datos_extraidos, texto
    responder("30 × 20 × 10 cm")
    for texto in ("alta o baja", "no es alta", "me falta", "mediana"):
        assert "fragilidad" not in responder(texto).datos_extraidos, texto
    assert responder("media").accion_sugerida == "cotizacion_completada"


def test_documentos_y_celulares_solo_aceptan_el_numero_completo(db_session, monkeypatch):
    from app.modules.asistente import wizard
    from app.modules.shipments.model import Shipment

    monkeypatch.setattr(wizard, "_consultar_persona", lambda *_: pytest.fail("Consulta de DNI inesperada"))
    ctx = {}

    def enviar(mensaje, campo):
        resp = _chat(db_session, mensaje, ctx)
        assert resp.campo_esperado == campo, (mensaje, resp.respuesta)
        ctx["datos_acumulados"] = resp.datos_extraidos
        return resp

    enviar("Quiero enviar ropa a Angasmarca", None)
    enviar("Acepto", "remitente_dni")
    for mensaje in ("1234567", "123456789", "DNI 12345678"):
        enviar(mensaje, "remitente_dni")
    enviar("Usar RUC", "remitente_ruc")
    enviar("Usar DNI", "remitente_dni")
    enviar("Usar RUC", "remitente_ruc")
    for mensaje in ("2012345678", "201234567890", "20A23456789"):
        enviar(mensaje, "remitente_ruc")
    enviar("20123456789", "razon_social")
    enviar("Empresa Prueba SAC", "remitente_telefono")
    for mensaje in ("812345678", "91234567", "9123456789", "tel 912345678"):
        enviar(mensaje, "remitente_telefono")
    enviar("912345678", "destinatario_dni")
    enviar("Ana Prueba", "destinatario_dni")
    enviar("Usar nombre", "nombre_sin_dni")
    enviar("Ana Prueba", "destinatario_telefono")
    enviar("Omitir", "peso_kg")
    enviar("2 kg, 30x20x10 cm, fragilidad baja", None)
    assert enviar("Confirmar", None).accion_sugerida == "elegir_metodo_pago"
    envio = db_session.query(Shipment).one()
    assert (envio.sender_document_type, envio.sender_document_number) == ("RUC", "20123456789")
    assert envio.sender_phone == "912345678" and not envio.recipient_phone


def test_corrige_contactos_y_no_confirma_sin_medidas(db_session, monkeypatch):
    from app.modules.asistente import wizard
    from app.modules.shipments.model import Shipment

    monkeypatch.setattr(wizard, "_consultar_persona", lambda db, dni: ("Persona Prueba", "912345678"))
    ctx = {}

    def responder(mensaje):
        resp = _chat(db_session, mensaje, ctx)
        ctx["datos_acumulados"] = resp.datos_extraidos
        return resp

    responder("Quiero enviar ropa a Angasmarca")
    responder("Acepto")
    assert "varios DNI" in responder("71000001 y 71000002").respuesta
    responder("71000001")
    assert "destinatario_nombre" not in responder("no tengo DNI").datos_extraidos
    assert "otro celular" in responder("71000002").respuesta
    assert "destinatario_telefono" not in responder("999999999").datos_extraidos
    assert "destinatario_telefono" not in responder("987654321 o 923456781").datos_extraidos
    responder("923456781")
    resumen = responder("2 kg, 30x20x10 cm, fragilidad baja")
    assert resumen.accion_sugerida == "pendiente_confirmacion"
    del ctx["datos_acumulados"]["alto_cm"]
    assert "dimensiones" in responder("Confirmar").respuesta
    assert db_session.query(Shipment).count() == 0
    assert responder("25x15x12").accion_sugerida == "pendiente_confirmacion"
    assert responder("Sí").accion_sugerida == "elegir_metodo_pago"
    envio = db_session.query(Shipment).one()
    assert envio.height_cm == 12 and envio.recipient_phone == "923456781"


def test_datos_de_recojo_y_chat_requieren_acceso_interno(api_client, secretaria_headers, admin_headers):
    for path in ("asistente/recojo-externo", "asistente/recojo-externo/1", "logs/asistente", "logs/asistente/reporte"):
        assert api_client.get(f"/api/v1/{path}").status_code == 401
    assert api_client.get("/api/v1/asistente/recojo-externo", headers=secretaria_headers).status_code == 200
    assert api_client.get("/api/v1/logs/asistente", headers=admin_headers).status_code == 200


def test_cotizacion_hasta_preregistro_sin_inyectar_datos(db_session, monkeypatch):
    from app.modules.asistente import wizard
    from app.modules.shipments.model import Shipment

    monkeypatch.setattr(wizard, "_consultar_persona", lambda db, dni: (None, None))
    ctx = {"historial": []}
    for mensaje in (
        "Cotizar de Angasmarca a Trujillo", "ropa", "2", "30x20x10", "baja", "Sí", "Acepto",
        "71000001", "Ana Prueba", "912345678", "71000002", "Juan Prueba", "923456781",
    ):
        resp = _chat(db_session, mensaje, ctx)
        ctx["datos_acumulados"] = resp.datos_extraidos
        ctx["historial"].extend([{"rol": "usuario", "texto": mensaje}, {"rol": "asistente", "texto": resp.respuesta}])
    assert resp.accion_sugerida == "pendiente_confirmacion", resp.respuesta
    assert db_session.query(Shipment).count() == 0
    confirmado = _chat(db_session, "Sí", ctx)
    assert confirmado.accion_sugerida == "elegir_metodo_pago", confirmado.respuesta
    envio = db_session.query(Shipment).one()
    assert (envio.origin, envio.destination) == ("Angasmarca", "Trujillo")
    assert envio.privacy_accepted_at
    pago = _chat(db_session, "en agencia", {"datos_acumulados": confirmado.datos_extraidos})
    assert pago.accion_sugerida == "preregistro_creado"


def test_recojo_conserva_agencia_y_espera_confirmacion(db_session):
    ctx = {}
    for mensaje in (
        "Quiero solicitar un recojo externo de encomienda", "Shalom", "Sede de prueba 123",
        "Shorey", "ropa", "5 kg", "30x20x10", "baja", "Sí", "Acepto",
        "Lima", "Ana Prueba", "Omitir",
    ):
        resp = _chat(db_session, mensaje, ctx)
        assert resp.intencion_detectada == "recojo_externo", (mensaje, resp.respuesta)
        ctx["datos_acumulados"] = resp.datos_extraidos
    assert not service.list_solicitudes_recojo(db_session)
    assert _chat(db_session, "Cancelar", ctx).accion_sugerida == "recojo_cancelado"
    assert not service.list_solicitudes_recojo(db_session)
    resp = _chat(db_session, "Confirmar", ctx)
    assert resp.accion_sugerida == "recojo_creado", resp.respuesta
    solicitud, = service.list_solicitudes_recojo(db_session)
    assert solicitud.codigo_solicitud in resp.respuesta
    assert solicitud.agencia_o_direccion_llegada == "Sede de prueba 123"


def test_recojo_externo_pide_agencia(db_session):
    resp = _chat(db_session, "quiero solicitar un recojo externo de encomienda")
    assert resp.intencion_detectada == "recojo_externo"
    assert "agencia" in resp.respuesta.lower()


def test_recojo_externo_detecta_agencia_shalom(db_session):
    # Sin SEARCH_API_KEY la búsqueda web no está disponible: pide la dirección,
    # pero igualmente debe enrutar a recojo_externo (no a pre_registro/tracking).
    resp = _chat(db_session, "en shalom")
    assert resp.intencion_detectada == "recojo_externo"


def test_tracking_pide_codigo(db_session):
    resp = _chat(db_session, "quiero rastrear mi paquete")
    assert resp.intencion_detectada == "tracking"
    assert "seguimiento" in resp.respuesta.lower()


def test_cotizacion_completa_muestra_precio(db_session):
    datos = {
        "_wizard": "cotizacion",
        "destino": "Shorey",
        "descripcion": "ropa",
        "peso_kg": 3,
        "largo_cm": 30,
        "ancho_cm": 20,
        "alto_cm": 15,
    }
    # Falta solo la fragilidad: al darla, debe cerrar con el precio estimado.
    resp = _chat(db_session, "fragilidad baja", contexto={"datos_acumulados": datos})
    assert resp.intencion_detectada == "cotizacion"
    assert "Precio estimado" in resp.respuesta


def test_pre_registro_confirma_crea_y_pide_metodo_pago(db_session):
    datos = {
        "_wizard": "pre_registro",
        "_confirmado": False,
        "remitente_dni": "70123456",
        "remitente_nombre": "Juan Perez",
        "destinatario_dni": "70876543",
        "destinatario_nombre": "Maria Lopez",
        "destino": "Shorey",
        "descripcion": "ropa",
        "peso_kg": 3,
        "largo_cm": 30,
        "ancho_cm": 20,
        "alto_cm": 15,
            "fragilidad": "BAJA",
            "aviso_privacidad_aceptado": True,
            "version_aviso_privacidad": "2026-10-11",
    }
    resp = _chat(db_session, "sí", contexto={"datos_acumulados": datos})
    assert resp.accion_sugerida == "elegir_metodo_pago"
    assert resp.datos_extraidos.get("encomienda_id")

    # Elegir pago en línea debe redirigir al pago online.
    resp2 = _chat(db_session, "en línea", contexto={"datos_acumulados": resp.datos_extraidos})
    assert resp2.accion_sugerida == "pagar_online"


def test_validar_coherencia_detecta_incoherencia(db_session):
    payload = ValidacionCoherenciaRequest(
        tipo_contenido="ALIMENTOS",
        descripcion="refrigeradora",
        peso_kg="20",
        largo_cm="60",
        ancho_cm="60",
        alto_cm="170",
        fragilidad="MEDIA",
        orientacion_base="LARGO_ANCHO",
    )
    resultado = service.validar_coherencia_paquete(db_session, payload)
    assert isinstance(resultado, dict)
    assert "advertencias" in resultado
    assert "tiene_advertencias" in resultado


def _campos_advertidos(db_session, descripcion):
    payload = ValidacionCoherenciaRequest(
        tipo_contenido="OTROS", descripcion=descripcion,
    )
    resultado = service.validar_coherencia_paquete(db_session, payload)
    return {adv["campo"] for adv in resultado["advertencias"]}


def test_validar_coherencia_marca_descripcion_sin_sentido(db_session):
    # Teclazos, patrones repetidos o solo números deben marcar la descripción.
    for basura in ("asdasdasd", "1111111", "qwerty", "aaaa", "..."):
        assert "descripcion" in _campos_advertidos(db_session, basura), basura


def test_validar_coherencia_no_molesta_descripciones_reales(db_session):
    # Descripciones válidas no deben generar advertencia en la descripción.
    for real in ("ropa", "documentos varios", "repuestos de auto", "dvd"):
        assert "descripcion" not in _campos_advertidos(db_session, real), real


def test_preregistro_chat_paquete_que_debe_ir_parado(db_session):
    """Regresión: un paquete que debe ir parado (p. ej. 'cocina') fallaba al
    pre-registrar desde el chat porque el wizard fijaba orientacion_base=LARGO_ANCHO.
    Ahora el wizard elige una base segura según las dimensiones."""
    from app.modules.asistente.wizard import _crear_preregistro_desde_chat

    datos = {
        "remitente_dni": "17935065",
        "remitente_nombre": "JAIME ANGEL YEPEZ BENITES",
        "remitente_telefono": "968222374",
        "destinatario_dni": "76619947",
        "destinatario_nombre": "ANGEL STEFANO YEPEZ ZAPATA",
        "destinatario_telefono": "954684440",
        "destino": "Shorey",
        "descripcion": "cocina",
        "peso_kg": "50",
        "largo_cm": "120",
        "ancho_cm": "50",
        "alto_cm": "75",
            "fragilidad": "MEDIA",
            "aviso_privacidad_aceptado": True,
            "version_aviso_privacidad": "2026-10-11",
    }
    shipment = _crear_preregistro_desde_chat(db_session, datos, "sess-test")
    assert shipment is not None
    assert shipment.shipment_code
