import json
from pathlib import Path

import numpy as np
from pipeline import areas, common


def area(i, name, km, **k):
    return dict(properties=dict(id=i, name=name, activities=["downhill"], status="operating", places=[dict(iso3166_1Alpha2="AT", localized=dict(en=dict(locality="Ort", region="Tyrol")))],
                                statistics=dict(runs=dict(byActivity=dict(downhill=dict(byDifficulty=dict(easy=dict(lengthInKm=km), freeride=dict(lengthInKm=99)))))), **k))


def lift(i, ids, z=(1000, 1800), lo=11.5, **k):
    return dict(geometry=dict(type="LineString", coordinates=[[lo, 47.2, z[0]], [lo + .01, 47.21, z[1]]]), properties=dict(id=i, status="operating", liftType=k.pop("type", "gondola"), skiAreas=[dict(properties=dict(id=a)) for a in ids], **k))


def test_collect():
    A = [area("a", "Klein", 20), area("b", "Groß", 60), area("v", "Verbund", 80), area("z", "Zu", 9), area("p", "Privat", 9), area("f", "Fern", 9), area("t", "Teppich", .1)]
    A[3]["properties"]["status"] = "abandoned"
    L = [lift(f"a{k}", ["a", "v"], (1000, 1500 + k)) for k in range(4)] + [lift(f"b{k}", ["b", "v"], (900 + k, 2000)) for k in range(6)]
    L += [lift("z", ["z"]), lift("p", ["p"], access="private"), lift("f", ["f"], lo=5.51), lift("t", ["t"], type="magic_carpet")]
    r, n = areas.collect(A, L)
    assert [x["name"] for x in r] == ["Groß", "Klein"] and n == 1
    assert r[0]["t"][2] == 2000 and r[0]["b"][2] == 900 and r[1]["t"][2] == 1503 and r[0]["km"] == 60
    assert "Verbund" in r[0]["find"] and r[0]["land"] == ["AT"]


def test_short():
    assert areas.short("Val Gardena, Gröden, Gherdëina") == "Val Gardena" and areas.short("Lech/Zürs") == "Lech/Zürs"
    assert areas.short("4 Vallées – Verbier/La Tzoumaz/Nendaz") == "4 Vallées – Verbier"
    assert areas.short("Skicircus Saalbach-Hinterglemm Leogang") == "Skicircus Saalbach …"


def test_rim():
    for lo, la, ok in ((7.302, 46.083, True), (12.37, 47.426, True), (7.15, 44.18, True), (9.19, 45.46, False), (7.0, 47.4, False), (11.57, 48.0, False)):
        assert areas.in_rim(lo, la) == ok, (lo, la)
