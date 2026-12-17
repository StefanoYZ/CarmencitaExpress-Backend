import pytest

from app.modules.optimization_poc.models.package import Package3D, is_upright_appliance
from app.modules.optimization_poc.models.truck import Truck3D
from app.modules.optimization_poc import service
from app.modules.optimization_poc.schema import RunRequest
from app.modules.optimization_poc.utils.geometry import generate_rotations, orientations


def build_package(description: str, content_type: str = "ELECTRONICOS") -> Package3D:
    return Package3D(
        id=1,
        codigo="TEST-UPRIGHT-001",
        descripcion=description,
        destino="Orocullay",
        orden_entrega=19,
        prioridad=1,
        fragilidad="MEDIA",
        peso_kg=80,
        largo_cm=75,
        ancho_cm=70,
        alto_cm=170,
        permite_rotacion=True,
        tipo_contenido=content_type,
        requires_packing=True,
    )


@pytest.mark.parametrize(
    "description",
    [
        "Refrigeradora embalada",
        "Cocina de seis hornillas",
        "Microondas",
        "Licuadora",
        "Olla arrocera",
        "Campana extractora",
        "Air fryer",
        "Lavadora",
        "Congeladora",
    ],
)
def test_appliances_keep_original_vertical_orientation(description):
    package = build_package(description)

    assert is_upright_appliance(package) is True
    assert generate_rotations(package) == [(70, 170, 75)]
    assert orientations(package, allow_rotation=True) == [(70, 170, 75, "LWH")]


def test_regular_package_can_still_rotate():
    package = build_package("Caja de ropa", content_type="ROPA")

    assert is_upright_appliance(package) is False
    assert len(generate_rotations(package)) > 1
    assert len(orientations(package, allow_rotation=True)) > 1


def test_worst_fit_reports_packages_that_do_not_fit(monkeypatch):
    truck = Truck3D(
        id="TEST_TRUCK",
        nombre="Camion test",
        largo_cm=160,
        ancho_cm=100,
        alto_cm=100,
        capacidad_peso_kg=5000,
    )
    packages = [
        Package3D(
            id=index,
            codigo=f"QA-WF-{index:03d}",
            descripcion=f"Caja QA {index}",
            destino="Orocullay" if index % 2 else "Angasmarca",
            orden_entrega=index,
            prioridad=index,
            fragilidad="BAJA",
            peso_kg=10,
            largo_cm=80,
            ancho_cm=80,
            alto_cm=80,
            tipo_contenido="ROPA",
            orientacion_base="LARGO_ANCHO",
        )
        for index in range(1, 13)
    ]

    monkeypatch.setattr(service, "get_truck", lambda _: truck.to_schema())
    monkeypatch.setattr(service, "list_packages", lambda **kwargs: packages)
    result = service.run_worst_fit(RunRequest(truck_id=truck.id))
    assert len(result.placements) == 2
    assert len(result.unplaced_packages) == 10
    assert result.metrics.overlap_violations == result.metrics.boundary_violations == 0
