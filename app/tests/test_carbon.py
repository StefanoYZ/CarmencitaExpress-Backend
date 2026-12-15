from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.modules.optimization_poc import carbon
from app.modules.optimization_poc.schema import RunRequest
from app.modules.optimization_poc.service import run_worst_fit


@pytest.fixture
def meter(monkeypatch):
    tracker = Mock()
    tracker.stop_task.return_value = SimpleNamespace(energy_consumed=2e-7, emissions=5e-8)
    monkeypatch.setattr(carbon.settings, "carbon_country", "PER")
    monkeypatch.setattr(carbon, "_tracker", tracker)
    monkeypatch.setattr(carbon, "_runs", 0)
    return tracker


def test_simulation_keeps_original_units_and_survives_meter_failure(meter):
    request = RunRequest(package_limit=3)
    first = run_worst_fit(request)
    assert first.metrics.codecarbon.model_dump() == {
        "country": "PER", "energy_kwh": 2e-7, "emissions_kg_co2e": 5e-8,
    }
    meter.stop_task.side_effect = RuntimeError("sensor unavailable")
    second = run_worst_fit(request)
    assert second.metrics.codecarbon is None
    assert first.placements == second.placements


def test_overlapping_measurements_are_discarded(meter):
    @carbon.measure_simulation
    def outer():
        return run_worst_fit(RunRequest(package_limit=2))

    assert outer().metrics.codecarbon is None
    meter.start_task.assert_called_once()
    assert run_worst_fit(RunRequest(package_limit=2)).metrics.codecarbon is not None
