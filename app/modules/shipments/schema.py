from datetime import datetime
import math
import re

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.shipments.constants import (
    FRAGILITY_VALUES,
    MAX_DIMENSION_CM,
    MAX_ENVELOPE_WEIGHT_KG,
    MAX_WEIGHT_KG,
    SHIPMENT_STATUS_VALUES,
)

EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
BASE_ORIENTATION_VALUES = {"LARGO_ANCHO", "LARGO_ALTO", "ANCHO_ALTO"}
BASE_VERTICAL_DIMENSION = {
    "LARGO_ANCHO": "height",
    "LARGO_ALTO": "width",
    "ANCHO_ALTO": "length",
}
VERTICAL_ONLY_CONTENT_KEYWORDS = (
    "refrigeradora",
    "refrigerador",
    "refri",
    "congeladora",
    "congelador",
    "cocina",
    "microondas",
    "licuadora",
    "lavadora",
    "secadora",
    "air fryer",
    "freidora",
    "olla arrocera",
    "extractora",
    "electrodomestico",
    "electrodomesticos",
)
PUBLIC_PRIVACY_NOTICE_VERSION = "2026-10-11"
PUBLIC_PRIVACY_NOTICE_TEXT = (
    "CARMENCITA EXPRESS CARGO S.A.C. (RUC 20609708850) tratará los datos del remitente y destinatario "
    "necesarios para registrar, gestionar, transportar y entregar el envío solicitado. La información se "
    "almacena en la base de datos de la empresa conforme a la Ley N.° 29733 y su reglamento."
)


class ShipmentPayloadBase(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    sender_document_type: str = Field(alias="remitente_tipo_documento")
    sender_document_number: str = Field(alias="remitente_numero_documento")
    sender_name: str = Field(alias="remitente_nombre")
    sender_address: str | None = Field(default=None, alias="remitente_direccion")
    sender_phone: str | None = Field(default=None, alias="remitente_telefono")
    sender_email: str | None = Field(default=None, alias="remitente_correo")

    recipient_document_type: str | None = Field(default=None, alias="destinatario_tipo_documento")
    recipient_document_number: str | None = Field(default=None, alias="destinatario_numero_documento")
    recipient_name: str = Field(alias="destinatario_nombre")
    recipient_address: str | None = Field(default=None, alias="destinatario_direccion")
    recipient_phone: str | None = Field(default=None, alias="destinatario_telefono")
    recipient_email: str | None = Field(default=None, alias="destinatario_correo")

    origin: str = Field(default="Trujillo", alias="origen")
    destination: str = Field(alias="destino")
    description: str = Field(alias="descripcion")
    content_type: str | None = Field(default=None, alias="tipo_contenido")
    weight_kg: float = Field(alias="peso_kg")
    length_cm: float = Field(alias="largo_cm")
    width_cm: float = Field(alias="ancho_cm")
    height_cm: float = Field(alias="alto_cm")
    fragility: str = Field(alias="fragilidad")
    base_orientation: str | None = Field(default=None, alias="orientacion_base")

    @field_validator("sender_document_type", "sender_document_number")
    @classmethod
    def required_text(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Completa este campo.")
        return value.strip()

    @field_validator("sender_name", "recipient_name", "description")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = _normalize_spaces(value)
        if not normalized:
            raise ValueError("Completa este campo.")
        return normalized

    @field_validator("origin", "destination")
    @classmethod
    def normalize_route(cls, value: str) -> str:
        normalized = _normalize_spaces(value)
        if not normalized:
            raise ValueError("Elige el origen y el destino.")
        return normalized

    @field_validator(
        "sender_address",
        "sender_phone",
        "sender_email",
        "recipient_document_number",
        "recipient_address",
        "recipient_phone",
        "recipient_email",
    )
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("sender_address", "recipient_address")
    @classmethod
    def normalize_optional_address(cls, value: str | None) -> str | None:
        normalized = _normalize_spaces(value)
        return normalized or None

    @field_validator("sender_document_type", "recipient_document_type", "content_type")
    @classmethod
    def normalize_codes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized.upper() if normalized else None

    @field_validator("sender_phone", "recipient_phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not re.fullmatch(r"[0-9]+", value):
            raise ValueError("Ingresa solo números en el celular.")
        if len(value) != 9:
            raise ValueError("El celular debe tener 9 dígitos.")
        if not value.startswith("9"):
            raise ValueError("El celular debe empezar con 9.")
        if len(set(value)) == 1:
            raise ValueError("El celular no puede repetir el mismo dígito 9 veces.")
        return value

    @field_validator("sender_email", "recipient_email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        email = value.strip().lower()
        if not EMAIL_PATTERN.fullmatch(email):
            raise ValueError("Ingresa un correo válido.")
        return email

    @field_validator("weight_kg")
    @classmethod
    def weight_must_be_positive(cls, value: float) -> float:
        if not math.isfinite(value) or value <= 0:
            raise ValueError("El peso debe ser mayor a 0.")
        if value > MAX_WEIGHT_KG:
            raise ValueError(f"El peso no debe superar {MAX_WEIGHT_KG:g} kg.")
        return value

    @field_validator("length_cm", "width_cm", "height_cm")
    @classmethod
    def dimensions_must_be_non_negative(cls, value: float) -> float:
        if not math.isfinite(value) or value < 0:
            raise ValueError("El largo, el ancho y el alto no pueden ser negativos.")
        if value > MAX_DIMENSION_CM:
            raise ValueError(f"Las medidas no deben superar {MAX_DIMENSION_CM:g} cm.")
        return value

    @field_validator("fragility")
    @classmethod
    def normalize_fragility(cls, value: str) -> str:
        fragility = value.strip().upper() if value else ""
        if fragility not in FRAGILITY_VALUES:
            raise ValueError("Elige fragilidad baja, media o alta.")
        return fragility

    @field_validator("content_type")
    @classmethod
    def normalize_content_type(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Elige el tipo de contenido.")
        return normalized

    @field_validator("base_orientation")
    @classmethod
    def normalize_base_orientation(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if normalized not in BASE_ORIENTATION_VALUES:
            raise ValueError(
                "Elige una de las tres caras del paquete como base."
            )
        return normalized

    @model_validator(mode="after")
    def validate_document_numbers(self):
        _validate_document_number(self.sender_document_type, self.sender_document_number, "remitente")
        if self.recipient_document_number:
            _validate_document_number(
                self.recipient_document_type,
                self.recipient_document_number,
                "destinatario",
            )
        if self.origin.casefold() == self.destination.casefold():
            raise ValueError("El destino debe ser diferente al origen.")
        if self.content_type != "DOCUMENTOS" and any(
            dimension <= 0
            for dimension in (self.length_cm, self.width_cm, self.height_cm)
        ):
            raise ValueError("Las medidas del paquete deben ser mayores a 0.")
        if self.content_type != "DOCUMENTOS" and not self.base_orientation:
            raise ValueError("Elige la cara que servirá de base.")
        if self.content_type != "DOCUMENTOS" and not _base_orientation_is_safe(
            content_type=self.content_type,
            description=self.description,
            fragility=self.fragility,
            base_orientation=self.base_orientation,
            length_cm=self.length_cm,
            width_cm=self.width_cm,
            height_cm=self.height_cm,
        ):
            raise ValueError(
                "Con esta base, el paquete viajaría acostado. Elige una cara que lo mantenga de pie."
            )
        if self.content_type == "DOCUMENTOS":
            if self.weight_kg > MAX_ENVELOPE_WEIGHT_KG:
                raise ValueError(
                    f"Un sobre no puede pesar más de {MAX_ENVELOPE_WEIGHT_KG:g} kg."
                )
            self.base_orientation = None
        return self

    @model_validator(mode="after")
    def validate_distinct_contact(self):
        # Regla de negocio: si remitente y destinatario son la MISMA persona
        # (mismo DNI), pueden compartir teléfono y correo. Si son personas
        # distintas (o el destinatario no se identifica con DNI), no se permite
        # que compartan el mismo teléfono ni el mismo correo.
        same_person = bool(
            self.sender_document_number
            and self.recipient_document_number
            and self.sender_document_number.strip() == self.recipient_document_number.strip()
        )
        if same_person:
            return self
        if self.sender_phone and self.recipient_phone and self.sender_phone == self.recipient_phone:
            raise ValueError(
                "Solo puedes usar el mismo celular si el remitente y el destinatario tienen el mismo DNI."
            )
        if self.sender_email and self.recipient_email and self.sender_email == self.recipient_email:
            raise ValueError(
                "Solo puedes usar el mismo correo si el remitente y el destinatario tienen el mismo DNI."
            )
        return self


class ShipmentCreate(ShipmentPayloadBase):
    # Internal registrations may retain the same evidence, but do not require it.
    privacy_notice_accepted: bool | None = Field(default=None, alias="aviso_privacidad_aceptado")
    privacy_notice_version: str | None = Field(default=None, alias="version_aviso_privacidad")


class ShipmentPreRegistrationCreate(ShipmentPayloadBase):
    privacy_notice_accepted: bool = Field(alias="aviso_privacidad_aceptado")
    privacy_notice_version: str = Field(alias="version_aviso_privacidad")

    @field_validator("privacy_notice_accepted")
    @classmethod
    def require_privacy_notice_acceptance(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("Lee y acepta el aviso de privacidad para continuar.")
        return value

    @field_validator("privacy_notice_version")
    @classmethod
    def require_current_privacy_notice(cls, value: str) -> str:
        if value.strip() != PUBLIC_PRIVACY_NOTICE_VERSION:
            raise ValueError("Revisa y acepta la versión vigente del aviso de privacidad.")
        return PUBLIC_PRIVACY_NOTICE_VERSION


class ShipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    shipment_code: str = Field(alias="codigo_encomienda")

    sender_document_type: str = Field(alias="remitente_tipo_documento")
    sender_document_number: str = Field(alias="remitente_numero_documento")
    sender_name: str = Field(alias="remitente_nombre")
    sender_address: str | None = Field(default=None, alias="remitente_direccion")
    sender_phone: str | None = Field(default=None, alias="remitente_telefono")

    recipient_document_type: str | None = Field(default=None, alias="destinatario_tipo_documento")
    recipient_document_number: str | None = Field(default=None, alias="destinatario_numero_documento")
    recipient_name: str = Field(alias="destinatario_nombre")
    recipient_address: str | None = Field(default=None, alias="destinatario_direccion")
    recipient_phone: str | None = Field(default=None, alias="destinatario_telefono")

    origin: str = Field(alias="origen")
    destination: str = Field(alias="destino")
    description: str = Field(alias="descripcion")
    content_type: str | None = Field(default=None, alias="tipo_contenido")
    weight_kg: float = Field(alias="peso_kg")
    length_cm: float = Field(alias="largo_cm")
    width_cm: float = Field(alias="ancho_cm")
    height_cm: float = Field(alias="alto_cm")
    fragility: str = Field(alias="fragilidad")
    base_orientation: str | None = Field(default=None, alias="orientacion_base")
    registration_origin: str | None = Field(default=None, alias="origen_registro")
    status: str = Field(alias="estado")
    cancellation_reason: str | None = Field(default=None, alias="motivo_anulacion")
    canceled_at: datetime | None = Field(default=None, alias="fecha_anulacion")
    delivered_at: datetime | None = Field(default=None, alias="fecha_entrega")
    delivery_receiver_document: str | None = Field(default=None, alias="dni_receptor_entrega")
    digital_signature_base64: str | None = Field(default=None, alias="firma_digital_base64")
    security_key: str | None = Field(default=None, alias="clave_seguridad")
    agency_id: int | None = None
    privacy_notice_version: str | None = Field(default=None, alias="version_aviso_privacidad")
    privacy_accepted_at: datetime | None = Field(default=None, alias="fecha_aceptacion_aviso_privacidad")
    privacy_channel: str | None = Field(default=None, alias="canal_aviso_privacidad")
    created_at: datetime = Field(alias="fecha_creacion")
    updated_at: datetime = Field(alias="fecha_actualizacion")


class ShipmentUpdate(ShipmentPayloadBase):
    status: str | None = Field(default=None, alias="estado")

    @field_validator("status")
    @classmethod
    def normalize_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        status = value.strip().upper() if value else ""
        if status not in SHIPMENT_STATUS_VALUES:
            raise ValueError("Elige un estado válido para la encomienda.")
        return status


class ShipmentPreRegistrationResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    registration_token: str | None = None

    id: int
    shipment_code: str = Field(alias="codigo_encomienda")
    status: str = Field(alias="estado")
    registration_origin: str = Field(alias="origen_registro")
    message: str = Field(alias="mensaje")


class PrivacyNoticeResponse(BaseModel):
    version: str
    text: str


class ConfirmPreRegistrationRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    base_orientation: str | None = Field(default=None, alias="orientacion_base")

    @field_validator("base_orientation")
    @classmethod
    def normalize_base_orientation(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not normalized:
            return None
        if normalized not in BASE_ORIENTATION_VALUES:
            raise ValueError(
                "Elige una de las tres caras del paquete como base."
            )
        return normalized


class ShipmentCancelRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    reason: str = Field(alias="motivo")

    @field_validator("reason")
    @classmethod
    def reason_is_required(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Indica el motivo de la anulación.")
        return value.strip()


class ShipmentDeleteResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    success: bool
    message: str
    id: int
    shipment_code: str = Field(alias="codigo_encomienda")
    status: str = Field(alias="estado")
    cancellation_reason: str | None = Field(default=None, alias="motivo_anulacion")
    canceled_at: datetime | None = Field(default=None, alias="fecha_anulacion")
    charge_reversal: str = Field(default="PENDIENTE_NO_INTEGRADO", alias="reversion_cobro")


class LabelQrPayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    shipment_code: str = Field(alias="codigo_encomienda")
    origin: str = Field(alias="origen")
    destination: str = Field(alias="destino")
    tracking: str


class ShipmentLabelResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    shipment_code: str = Field(alias="codigo_encomienda")
    origin: str = Field(alias="origen")
    destination: str = Field(alias="destino")
    sender: str = Field(alias="remitente")
    recipient: str = Field(alias="destinatario")
    qr_payload: LabelQrPayload


class DeliveryRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    receiver_document: str = Field(
        validation_alias=AliasChoices("dni_receptor", "dni_receptor_entrega"),
        serialization_alias="dni_receptor",
    )
    security_key: str | None = Field(default=None, alias="clave_seguridad")
    signature_base64: str | None = Field(default=None, alias="firma_base64")

    @field_validator("receiver_document")
    @classmethod
    def receiver_document_is_required(cls, value: str) -> str:
        document = value.strip() if value else ""
        if not document:
            raise ValueError("Ingresa el DNI de quien recibe la encomienda.")
        if not re.fullmatch(r"[0-9]+", document):
            raise ValueError("Ingresa solo números en el DNI de quien recibe la encomienda.")
        if len(document) != 8:
            raise ValueError("El DNI de quien recibe la encomienda debe tener 8 dígitos.")
        return document

    @field_validator("security_key", "signature_base64")
    @classmethod
    def normalize_optional_delivery_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class DeliveryResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    success: bool
    message: str
    id: int
    shipment_code: str = Field(alias="codigo_encomienda")
    status: str = Field(alias="estado")
    delivered_at: datetime = Field(alias="fecha_entrega")
    receiver_document: str = Field(alias="dni_receptor_entrega")
    signature_saved: bool = Field(alias="firma_guardada")


def _validate_document_number(document_type: str | None, document_number: str | None, field_name: str) -> None:
    document_type = (document_type or "").strip().upper()
    document_number = (document_number or "").strip()
    if document_type == "RUC" and not re.fullmatch(r"[0-9]{11}", document_number):
        raise ValueError(f"El RUC del {field_name} debe tener 11 dígitos.")
    if document_type != "DNI":
        return
    if not re.fullmatch(r"[0-9]+", document_number):
        raise ValueError(f"Ingresa solo números en el DNI del {field_name}.")
    if len(document_number) != 8:
        raise ValueError(f"El DNI del {field_name} debe tener 8 dígitos.")


def _normalize_spaces(value: str | None) -> str:
    return " ".join(str(value or "").strip().split())


def _base_orientation_is_safe(
    *,
    content_type: str | None,
    description: str | None,
    fragility: str | None,
    base_orientation: str | None,
    length_cm: float,
    width_cm: float,
    height_cm: float,
) -> bool:
    if not base_orientation:
        return False

    description_norm = _normalize_spaces(description).casefold()
    requires_upright = (
        (content_type or "").upper() == "ELECTRODOMESTICOS"
        or (fragility or "").upper() == "ALTA"
        or any(keyword in description_norm for keyword in VERTICAL_ONLY_CONTENT_KEYWORDS)
    )
    if not requires_upright:
        return True

    dimensions = {
        "length": float(length_cm),
        "width": float(width_cm),
        "height": float(height_cm),
    }
    vertical_key = BASE_VERTICAL_DIMENSION.get(base_orientation)
    vertical_value = dimensions.get(vertical_key or "", 0)
    largest_value = max(dimensions.values())
    return vertical_value >= largest_value / 1.3
