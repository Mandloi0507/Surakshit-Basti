import pytest
from fastapi.testclient import TestClient
from backend.app.main import app

client = TestClient(app)


def test_health_endpoints():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "healthy"}

    r_db = client.get("/health/db")
    assert r_db.status_code == 200
    assert r_db.json().get("database") == "connected"


def test_cells_api():
    r = client.get("/api/v1/cells?district_id=wayanad&limit=10")
    assert r.status_code == 200
    data = r.json()
    assert data.get("type") == "FeatureCollection"
    assert len(data.get("features", [])) > 0
    assert "thresholds" in data
    assert data["thresholds"]["red_zone_min"] == 0.65

    # Dynamic rainfall multiplier recalculation
    r_dyn = client.get("/api/v1/cells?district_id=wayanad&limit=5&rainfall_multiplier=1.5")
    assert r_dyn.status_code == 200
    assert r_dyn.json()["rainfall_multiplier"] == 1.5


def test_habitations_api():
    r = client.get("/api/v1/habitations?district_id=wayanad")
    assert r.status_code == 200
    data = r.json()
    assert data.get("type") == "FeatureCollection"

    r_table = client.get("/api/v1/habitations/priority-table?district_id=wayanad")
    assert r_table.status_code == 200
    assert isinstance(r_table.json(), list)


def test_sites_api():
    r = client.get("/api/v1/sites?district_id=wayanad")
    assert r.status_code == 200
    data = r.json()
    assert data.get("type") == "FeatureCollection"
    assert len(data.get("features", [])) > 0
    props = data["features"][0]["properties"]
    assert "verification_status" in props
    assert props["is_verified"] is False  # DEMO_SYNTHETIC sites must not be falsely labeled verified


def test_scenario_run_and_compare():
    # Run a simulation
    r_run = client.post("/api/v1/scenarios/run", json={
        "district_id": "wayanad",
        "name": "Integration Test Scenario",
        "rainfall_multiplier": 1.2,
        "solver_method": "greedy"
    })
    assert r_run.status_code == 200
    scen_id = r_run.json().get("scenario_id")
    assert scen_id is not None

    # Query assignments
    r_asgn = client.get(f"/api/v1/assignments?scenario_id={scen_id}")
    assert r_asgn.status_code == 200

    # CSV Export
    r_csv = client.get(f"/api/v1/assignments/export/csv?scenario_id={scen_id}")
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers.get("content-type", "")

    # GeoJSON Export includes indicative line flag
    r_geo = client.get(f"/api/v1/assignments/export/geojson?scenario_id={scen_id}")
    assert r_geo.status_code == 200
    flows = r_geo.json().get("features", [])
    if flows:
        assert "is_indicative_line" in flows[0]["properties"]

    # Restore baseline so DB stays clean at 1.0x after test
    r_base = client.post("/api/v1/scenarios/run", json={
        "district_id": "wayanad",
        "name": "Baseline Wayanad Relocation Plan",
        "rainfall_multiplier": 1.0,
        "solver_method": "greedy"
    })
    assert r_base.status_code == 200


def test_scenario_database_isolation():
    # Capture baseline habitations & sites
    base_habs = client.get("/api/v1/habitations/priority-table?district_id=wayanad").json()
    base_sites = client.get("/api/v1/sites?district_id=wayanad").json()["features"]
    base_haz_by_id = {h["id"]: h["hazard_score"] for h in base_habs}
    base_rem_by_id = {s["properties"]["id"]: s["properties"]["remaining_capacity"] for s in base_sites}

    # Run a hypothetical 1.8x stress scenario
    r_run = client.post("/api/v1/scenarios/run", json={
        "district_id": "wayanad",
        "name": "Isolation Stress Test 1.8x",
        "rainfall_multiplier": 1.8,
        "solver_method": "greedy"
    })
    assert r_run.status_code == 200
    scen_id = r_run.json()["scenario_id"]

    # Baseline endpoints (no scenario_id) MUST remain uncorrupted
    after_habs = client.get("/api/v1/habitations/priority-table?district_id=wayanad").json()
    after_sites = client.get("/api/v1/sites?district_id=wayanad").json()["features"]
    for h in after_habs:
        assert h["hazard_score"] == base_haz_by_id[h["id"]]
    for s in after_sites:
        assert s["properties"]["remaining_capacity"] == base_rem_by_id[s["properties"]["id"]]

    # Scenario-scoped endpoint MUST reflect the 1.8x hazard amplification
    scen_habs = client.get(f"/api/v1/habitations/priority-table?district_id=wayanad&scenario_id={scen_id}").json()
    assert any(h["hazard_score"] > base_haz_by_id[h["id"]] for h in scen_habs)

    # Reproducibility: identical scenario inputs produce identical assignment counts
    r_run2 = client.post("/api/v1/scenarios/run", json={
        "district_id": "wayanad",
        "name": "Isolation Stress Test 1.8x Repeat",
        "rainfall_multiplier": 1.8,
        "solver_method": "greedy"
    })
    assert r_run2.status_code == 200
    assert r_run2.json()["total_assigned"] == r_run.json()["total_assigned"]
    assert r_run2.json()["total_unassigned"] == r_run.json()["total_unassigned"]


def test_real_osm_roads_settlements_and_gis_candidates():
    from backend.app.core.settings import get_settings

    osm_dir = get_settings().DATA_PATH / "cache" / "osm"
    has_roads = (osm_dir / "wayanad_roads.geojson").exists()
    has_settlements = (osm_dir / "wayanad_settlements.geojson").exists()
    has_health = (osm_dir / "wayanad_health.geojson").exists()

    r_roads = client.get("/api/v1/roads?district_id=wayanad&limit=100")
    assert r_roads.status_code == 200
    expected_road_source = "osm_pbf_extract" if has_roads else "curated_fallback"
    assert r_roads.json()["road_source"] == expected_road_source
    assert len(r_roads.json()["features"]) > 0

    r_set = client.get("/api/v1/habitations/real-settlements?district_id=wayanad")
    assert r_set.status_code == 200
    if has_settlements:
        assert r_set.json()["total_count"] > 0
        assert r_set.json()["features"][0]["properties"]["demographics_available"] is False
    else:
        assert r_set.json()["total_count"] == 0
        assert r_set.json()["features"] == []

    r_cand = client.get("/api/v1/sites/gis-candidates?district_id=wayanad&limit=5")
    assert r_cand.status_code == 200
    assert r_cand.json()["total_count"] > 0
    assert r_cand.json()["features"][0]["properties"]["verification_status"] == "gis_screened"
    assert r_cand.json()["features"][0]["properties"]["capacity_status"] == "unverified"

    r_health = client.get("/api/v1/roads/health-facilities?district_id=wayanad")
    assert r_health.status_code == 200
    if has_health:
        assert r_health.json()["total_count"] > 0
    else:
        assert r_health.json()["total_count"] == 0

    r_ass = client.get("/api/v1/habitations/real-assessment?district_id=wayanad")
    assert r_ass.status_code == 200
    if has_settlements:
        assert r_ass.json()["total_settlements"] > 0
    else:
        assert r_ass.json()["total_settlements"] == 0
    assert r_ass.json()["verified_sites_available"] == 0


def test_real_osm_fallback_without_cache(monkeypatch, tmp_path):
    from backend.app.core.settings import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)

    r_roads = client.get("/api/v1/roads?district_id=wayanad&limit=100")
    assert r_roads.status_code == 200
    assert r_roads.json()["road_source"] == "curated_fallback"
    assert len(r_roads.json()["features"]) > 0

    r_set = client.get("/api/v1/habitations/real-settlements?district_id=wayanad")
    assert r_set.status_code == 200
    assert r_set.json()["total_count"] == 0
    assert r_set.json()["features"] == []


def test_background_jobs_and_admin_key_security(monkeypatch):
    r_job = client.post("/api/v1/jobs/scenarios/run", json={
        "district_id": "wayanad",
        "name": "Async Job Test",
        "rainfall_multiplier": 1.1,
        "solver_method": "greedy"
    })
    assert r_job.status_code == 202
    job_id = r_job.json()["job_id"]
    r_status = client.get(f"/api/v1/jobs/{job_id}")
    assert r_status.status_code == 200
    assert r_status.json()["status"] in ("PENDING", "PROCESSING", "COMPLETED")

    # Test admin key guard when ADMIN_API_KEY is configured
    from backend.app.core import settings as settings_mod
    monkeypatch.setattr(settings_mod.get_settings(), "ADMIN_API_KEY", "test-secret-key")
    assert client.post("/api/v1/seed/demo?district_id=wayanad").status_code == 403
    assert client.post("/api/v1/seed/demo?district_id=wayanad", headers={"X-API-Key": ""}).status_code == 403
    assert client.post("/api/v1/seed/demo?district_id=wayanad", headers={"X-API-Key": "wrong"}).status_code == 403

    # Production fail-closed when ADMIN_API_KEY is missing
    monkeypatch.setattr(settings_mod.get_settings(), "ADMIN_API_KEY", None)
    monkeypatch.setattr(settings_mod.get_settings(), "APP_ENV", "production")
    assert client.post("/api/v1/seed/demo?district_id=wayanad").status_code == 503

    # Invalid job ID -> 404, and FAILED job state transition
    assert client.get("/api/v1/jobs/nonexistent_job").status_code == 404
    from backend.app.services.job_service import create_job, execute_job, get_job
    j_fail = create_job("failing_test")
    execute_job(j_fail.job_id, lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    j_info = get_job(j_fail.job_id)
    assert j_info["status"] == "FAILED"
    assert "boom" in j_info["error"]
