import json
from pathlib import Path

import pandas as pd
import pytest

from scripts import import_datasets as imports


@pytest.fixture(scope="module")
def valid_motorisation_frame():
    count = 30_000
    return pd.DataFrame({
        "code_insee": [str(value).zfill(5) for value in range(1, count + 1)],
        "residences_principales": [100.0] * count,
        "residences_principales_avec_voiture": [50.0] * count,
        "taux_motorisation": [50.0] * count,
        "annee_motorisation": [2023] * count,
    })


def _fake_motorisation(frame):
    def run():
        imports.exporter(frame, "insee/communes_motorisation.csv")
    return run


def _fake_regions():
    features = [{
        "type": "Feature",
        "properties": {"code": f"R{index:02d}", "nom": f"Region {index}"},
        "geometry": {"type": "Point", "coordinates": [0, 0]},
    } for index in range(1, 27)]
    data = {"type": "FeatureCollection", "features": features}
    destination = imports.DATA / "insee/regions.geojson"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(data), encoding="utf-8")


def test_dry_run_validates_without_adopting_and_can_export_review_package(
        tmp_path, monkeypatch, valid_motorisation_frame):
    target = tmp_path / "dataset"
    existing = target / "insee/communes_motorisation.csv"
    existing.parent.mkdir(parents=True)
    existing.write_text("old snapshot", encoding="utf-8")
    review = tmp_path / "review-package"
    monkeypatch.setitem(imports.SOURCE_FUNCTIONS, "motorisation",
                        _fake_motorisation(valid_motorisation_frame))

    result = imports.executer_import(
        ["motorisation"], dry_run=True, target_dir=target, staging_output=review
    )

    assert result["status"] == "dry_run_validated"
    assert result["outputs"][0]["rows"] == 30_000
    assert existing.read_text(encoding="utf-8") == "old snapshot"
    assert not (target / "import_manifest.json").exists()
    review_manifest = json.loads((review / "import_manifest.json").read_text(encoding="utf-8"))
    assert review_manifest["status"] == "dry_run_validated"
    assert (review / "insee/communes_motorisation.csv").is_file()


def test_validated_import_adopts_files_and_records_hashes(tmp_path, monkeypatch,
                                                          valid_motorisation_frame):
    target = tmp_path / "dataset"
    monkeypatch.setitem(imports.SOURCE_FUNCTIONS, "motorisation",
                        _fake_motorisation(valid_motorisation_frame))

    result = imports.executer_import(["motorisation"], target_dir=target)

    destination = target / "insee/communes_motorisation.csv"
    manifest = json.loads((target / "import_manifest.json").read_text(encoding="utf-8"))
    assert result["status"] == "adopted"
    assert manifest["status"] == "adopted"
    assert manifest["outputs"][0]["path"] == "insee/communes_motorisation.csv"
    assert len(manifest["outputs"][0]["sha256"]) == 64
    assert len(pd.read_csv(destination, sep=";", dtype={"code_insee": str})) == 30_000


def test_partial_adoption_failure_restores_all_previous_files(tmp_path, monkeypatch,
                                                              valid_motorisation_frame):
    target = tmp_path / "dataset"
    motorisation_path = target / "insee/communes_motorisation.csv"
    regions_path = target / "insee/regions.geojson"
    manifest_path = target / "import_manifest.json"
    motorisation_path.parent.mkdir(parents=True)
    motorisation_path.write_text("old motorisation", encoding="utf-8")
    regions_path.write_text("old regions", encoding="utf-8")
    manifest_path.write_text("old manifest", encoding="utf-8")
    monkeypatch.setitem(imports.SOURCE_FUNCTIONS, "motorisation",
                        _fake_motorisation(valid_motorisation_frame))
    monkeypatch.setitem(imports.SOURCE_FUNCTIONS, "regions", _fake_regions)
    real_replace = imports.os.replace
    failure_injected = False

    def fail_on_new_regions(source, destination):
        nonlocal failure_injected
        source_path = Path(source)
        if (not failure_injected and source_path.name == "regions.geojson"
                and "dataset" in source_path.parts):
            failure_injected = True
            raise OSError("injected adoption failure")
        return real_replace(source, destination)

    monkeypatch.setattr(imports.os, "replace", fail_on_new_regions)

    with pytest.raises(OSError, match="injected adoption failure"):
        imports.executer_import(["motorisation", "regions"], target_dir=target)

    assert failure_injected
    assert motorisation_path.read_text(encoding="utf-8") == "old motorisation"
    assert regions_path.read_text(encoding="utf-8") == "old regions"
    assert manifest_path.read_text(encoding="utf-8") == "old manifest"


def test_geojson_geometry_validation_checks_coordinates():
    assert imports._valid_geometry({"type": "Point", "coordinates": [2.3, 48.8]})
    assert imports._valid_geometry({
        "type": "Polygon", "coordinates": [
            [[2.0, 48.0], [2.1, 48.0], [2.1, 48.1], [2.0, 48.0]]
        ]
    })
    assert not imports._valid_geometry({"type": "Point", "coordinates": [200, 95]})
    assert not imports._valid_geometry({"type": "Unknown", "coordinates": [0, 0]})


def test_join_diagnostics_count_communes_without_geometry(tmp_path):
    stage = tmp_path / "stage"
    insee = stage / "insee"
    insee.mkdir(parents=True)
    geometry = {
        "type": "FeatureCollection",
        "features": [{"properties": {"code": code}} for code in ("01001", "01002")],
    }
    (insee / "communes.geojson").write_text(json.dumps(geometry), encoding="utf-8")
    pd.DataFrame({"code_insee": ["01001", "01003"]}).to_csv(
        insee / "communes_revenus.csv", sep=";", index=False
    )

    result = imports._diagnostiquer_jointures(
        stage, ["insee/communes.geojson", "insee/communes_revenus.csv"]
    )

    assert result == [{
        "data_file": "insee/communes_revenus.csv",
        "geometry_communes": 2,
        "data_communes": 2,
        "matched_communes": 1,
        "data_codes_without_geometry": 1,
        "geometry_without_data_code": 1,
        "data_match_pct": 50.0,
    }]
