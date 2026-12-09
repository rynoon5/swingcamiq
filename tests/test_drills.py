import json
import re

import pytest

from conftest import server

DATA = json.loads((server.BASE_DIR / "static" / "drills.json").read_text(encoding="utf-8"))
DRILLS = DATA["drills"]
BY_ID = {d["id"]: d for d in DRILLS}


def test_ids_unique_and_slugs():
    ids = [d["id"] for d in DRILLS]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", i) for i in ids)


def test_shape():
    for d in DRILLS:
        assert d["family"] in ("full", "short", "putt"), d["id"]
        assert d["angle"] in ("face-on", "down-the-line"), d["id"]
        assert d["faults"] and set(d["faults"]) <= set(DATA["faultTags"]), d["id"]
        assert 2 <= len(d["steps"]) <= 4, d["id"]
        assert d["setup"] and d["reps"] and d["feel"] and d["name"], d["id"]


def test_fault_tags_are_the_spec_list():
    assert len(DATA["faultTags"]) == 28


def test_size():
    assert 36 <= len(DRILLS) <= 44


def test_gaps_covered():
    for tag in ("sway", "reverse-pivot", "loss-of-posture", "flat-top", "throwing-from-top"):
        assert any(tag in d["faults"] and d["family"] == "full" for d in DRILLS), tag


def test_replaced_drills_gone():
    for gone in ("Step-Away", "Box Drill", "Heel Lift", "Upward Brush", "Towel Behind Lead Elbow"):
        assert not any(gone in d["name"] for d in DRILLS), gone


def test_backwards_drills_fixed():
    assert "touching" in " ".join(BY_ID["hips-to-chair"]["steps"])
    setup = BY_ID["path-gate"]["setup"]
    assert "ahead of" in setup and "behind" in setup


def test_towel_trail_arm_is_three_quarter():
    d = BY_ID["towel-trail-arm"]
    assert "three-quarter" in d["reps"] + " ".join(d["steps"])


def test_fixed_ids_exist():
    for i in ("knuckle-check", "weak-grip-checkpoint", "towel-trail-arm", "hips-to-chair", "path-gate"):
        assert i in BY_ID


def test_server_loads_library():
    assert len(server.DRILLS) == len(DRILLS) and set(server.DRILLS_BY_ID) == set(BY_ID)


@pytest.mark.parametrize("defect", ["duplicate", "tag"])
def test_load_drills_rejects_duplicates_and_unknown_tags(tmp_path, defect):
    bad = json.loads(json.dumps(DATA))
    if defect == "duplicate":
        bad["drills"].append(dict(bad["drills"][0]))
    else:
        bad["drills"][0]["faults"] = ["not-a-tag"]
    p = tmp_path / "drills.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError):
        server.load_drills(p)
