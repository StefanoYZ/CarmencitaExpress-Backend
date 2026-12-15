"""Estimaciones del proceso del servidor durante la simulación de carga."""
import logging
from functools import wraps
from threading import Lock

from app.core.config import settings
from app.modules.optimization_poc.schema import CarbonEstimate

logger = logging.getLogger(__name__)
_lock = Lock()
_active = 0
_overlap = False
_tracker = None
_runs = 0


def _new_tracker(country):
    from codecarbon import OfflineEmissionsTracker

    tracker = OfflineEmissionsTracker(
        country_iso_code=country, tracking_mode="process",
        output_methods=[], log_level="error",
    )
    # La detección del hardware puede ser costosa en la primera tarea.
    tracker.start_task("warmup")
    tracker.stop_task()
    return tracker


def measure_simulation(run):
    @wraps(run)
    def measured(*args, **kwargs):
        global _tracker, _runs, _active, _overlap
        country = settings.carbon_country.strip().upper()
        if not country:
            return run(*args, **kwargs)
        # Una lectura del proceso no permite separar dos simulaciones simultáneas.
        with _lock:
            _active += 1
            _overlap = _active > 1
            measure = not _overlap
        try:
            if not measure:
                return run(*args, **kwargs)
            try:
                # CodeCarbon conserva el historial de tareas en memoria.
                if _tracker is None or _runs >= 256:
                    _tracker = _new_tracker(country)
                    _runs = 0
                _runs += 1
                _tracker.start_task()
            except Exception:
                _tracker = None
                logger.warning("No se pudo iniciar CodeCarbon", exc_info=True)
                return run(*args, **kwargs)

            estimate = None
            try:
                result = run(*args, **kwargs)
            finally:
                try:
                    data = _tracker.stop_task()
                    if data and data.energy_consumed > 0:
                        estimate = CarbonEstimate(
                            country=country, energy_kwh=data.energy_consumed,
                            emissions_kg_co2e=data.emissions,
                        )
                except Exception:
                    _tracker = None
                    logger.warning("No se pudo obtener la lectura de CodeCarbon", exc_info=True)
            with _lock:
                if not _overlap:
                    result.metrics.codecarbon = estimate
            return result
        finally:
            with _lock:
                _active -= 1

    return measured
