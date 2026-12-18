from time import perf_counter
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.modules.measurement_logs.service import start_service_phase
from app.modules.optimization_poc.algorithms import worst_fit
from app.modules.optimization_poc.carbon import measure_simulation
from app.modules.optimization_poc.models import Package3D, Truck3D
from app.modules.optimization_poc.repository import (
    get_truck,
    list_packages,
    list_packages_by_codes,
    list_registered_packages,
    list_registered_packages_by_codes,
    list_trucks,
)
from app.modules.optimization_poc.schema import Package, Placement, RunRequest, ScenarioResponse, SimulationResponse
from app.modules.optimization_poc.utils.metrics import calculate_metrics
from app.modules.optimization_poc.utils.progressive_loading import select_progressive_placement
from app.modules.optimization_poc.validators import is_weight_allowed, recompute_supported_weights


def get_scenario(limit: int | None = None, db: Session | None = None, agency_id: int | None = None) -> ScenarioResponse:
    return ScenarioResponse(
        packages=_source_packages(limit=limit, db=db, agency_id=agency_id),
        trucks=list_trucks(),
        coordinate_system={
            "x": "Ancho del camión",
            "y": "Altura del camión",
            "z": "Largo del camión",
            "origin": "(0,0,0) esquina inferior izquierda del fondo de la bodega, junto a la cabina",
            "front": "Z = 0 corresponde al fondo del camión, junto a la cabina.",
            "door": "Z = largo_cm es la puerta de carga",
        },
    )


@measure_simulation
def run_worst_fit(
    request: RunRequest, db: Session | None = None, agency_id: int | None = None,
    actor_user_id: int | None = None,
) -> SimulationResponse:
    truck_schema = get_truck(request.truck_id)
    if not truck_schema:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No encontramos el camión. Elige otro para simular la carga.")

    truck = Truck3D.from_schema(truck_schema)
    source_packages = packages_from_request(request, db=db, agency_id=agency_id)
    if db is not None:
        for package in source_packages:
            start_service_phase(
                db, "carga", encomienda_id=package.id, usuario_id=actor_user_id
            )
    packages = worst_fit.order_packages(
        [package for package in source_packages if package.requires_packing]
    )
    pending_packages = list(enumerate(packages))
    placements: list[Placement] = []
    unplaced: list[Package3D] = []
    total_weight = 0.0
    started = perf_counter()

    while pending_packages:
        overweight = [
            item
            for item in pending_packages
            if not is_weight_allowed(total_weight, item[1].peso_kg, truck)
        ]
        if overweight:
            overweight_indexes = {index for index, _ in overweight}
            unplaced.extend(package for _, package in overweight)
            pending_packages = [
                item
                for item in pending_packages
                if item[0] not in overweight_indexes
            ]
            if not pending_packages:
                break

        selection = select_progressive_placement(
            pending_packages=pending_packages,
            find_placement=worst_fit.find_placement,
            truck=truck,
            placements=placements,
            allow_rotation=request.allow_rotation,
        )
        if not selection:
            unplaced.extend(package for _, package in pending_packages)
            break

        original_index, package, placement = selection
        placements.append(placement)
        recompute_supported_weights(placements)
        total_weight += package.peso_kg
        pending_packages = [
            item
            for item in pending_packages
            if item[0] != original_index
        ]

    execution_ms = max(1, round((perf_counter() - started) * 1000))
    metrics = calculate_metrics(
        truck=truck,
        ordered_packages=packages,
        placements=placements,
        unplaced_packages=unplaced,
        execution_ms=execution_ms,
    )
    return SimulationResponse(
        simulation_id=f"poc-{uuid4().hex[:8]}",
        algorithm="WORST_FIT",
        truck=truck.to_schema(),
        input_count=len(source_packages),
        ordered_packages=[package.to_schema() for package in source_packages],
        placements=placements,
        unplaced_packages=[package.to_schema() for package in unplaced],
        metrics=metrics,
    )


def packages_from_request(request: RunRequest, db: Session | None = None, agency_id: int | None = None) -> list[Package3D]:
    if request.package_codes:
        packages = (
            list_registered_packages_by_codes(db, request.package_codes, agency_id=agency_id)
            if db is not None
            else list_packages_by_codes(request.package_codes)
        )
    else:
        packages = _source_packages(limit=request.package_limit, db=db, agency_id=agency_id)
    return [package if isinstance(package, Package3D) else Package3D.from_schema(package) for package in packages]


def _source_packages(limit: int | None, db: Session | None, agency_id: int | None = None) -> list[Package]:
    if db is not None:
        return list_registered_packages(db, limit=limit, agency_id=agency_id)
    return list_packages(limit=limit or 70, shuffled=False)
