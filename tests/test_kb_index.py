import os

from ple.kb import Index, Store


def doc(parts: list[tuple[str, str]], tables=(), fmt="pdf", scanned=(), ocr=(), error="") -> dict:
    return {
        "format": fmt,
        "parts": [{"id": pid, "title": f"page {pid}", "text": text, "source": "vector"} for pid, text in parts],
        "tables": [{"id": tid, "part": part, "rows": rows} for tid, part, rows in tables],
        "quality": {"scanned": list(scanned), "ocr": list(ocr), "notes": []},
        "error": error,
    }


def index(tmp_path) -> Index:
    idx = Index(str(tmp_path / "index.sqlite"))
    idx.add(
        "project/spec.pdf",
        doc(
            [
                ("p1", "General notes on submittals."),
                ("p2", "Voltage drop shall not exceed 3 percent at the farthest load."),
            ]
        ),
    )
    idx.add(
        "project/memo.pdf", doc([("p1", "The voltage on the bus is 480 V."), ("p2", "Drop ceilings in corridors.")])
    )
    return idx


def test_search_ranks_matching_part_first(tmp_path):
    hits = index(tmp_path).search("voltage drop")
    assert (hits[0].rel, hits[0].part) == ("project/spec.pdf", "p2")
    assert "Voltage" in hits[0].snippet or "voltage" in hits[0].snippet.lower()
    assert hits[0].score >= hits[-1].score


def test_search_filters_by_rel(tmp_path):
    hits = index(tmp_path).search("voltage", rel="project/memo.pdf")
    assert hits and all(h.rel == "project/memo.pdf" for h in hits)


def test_query_with_punctuation_is_safe(tmp_path):
    idx = index(tmp_path)
    for query in ['"', "AND OR NOT", "3/S-501", "NEAR(", "*", "", "   ", "-x", "col:value"]:
        idx.search(query)
    assert idx.search("") == []


def test_part_and_table_round_trip(tmp_path):
    idx = Index(str(tmp_path / "i.sqlite"))
    idx.add(
        "a.xlsx", doc([("Loads", "Tag\tkW")], tables=[("Loads", "Loads", [["Tag", "kW"], ["P-1", "15"]])], fmt="xlsx")
    )
    assert idx.part("a.xlsx", "Loads")["text"] == "Tag\tkW"
    assert idx.part("a.xlsx", "nope") is None
    assert idx.table("a.xlsx", "Loads") == [["Tag", "kW"], ["P-1", "15"]]
    assert idx.parts("a.xlsx") == [("Loads", "page Loads", "vector")]
    assert idx.tables("a.xlsx") == ["Loads"]


def test_add_replaces_a_doc(tmp_path):
    idx = Index(str(tmp_path / "i.sqlite"))
    idx.add("a.pdf", doc([("p1", "old words")]))
    idx.add("a.pdf", doc([("p1", "new words")]))
    assert idx.search("old") == [] and len(idx.search("new")) == 1


def test_docs_lists_quality_counts(tmp_path):
    idx = Index(str(tmp_path / "i.sqlite"))
    idx.add("s.pdf", doc([("p1", ""), ("p2", "x")], scanned=["p1", "p2"], ocr=["p1"]))
    idx.add("bad.pdf", doc([], error="PdfiumError: Failed to load"))
    infos = {d.rel: d for d in idx.docs()}
    assert (infos["s.pdf"].parts, infos["s.pdf"].scanned, infos["s.pdf"].ocr) == (2, 2, 1)
    assert infos["bad.pdf"].error.startswith("PdfiumError")


def test_store_evicts_oldest_cache_first(tmp_path):
    store = Store(str(tmp_path / "kb"), cache_limit=100)
    paths = []
    for n in range(3):
        path = store.cache_path(f"f{n}", ".pdf")
        with open(path, "wb") as f:
            f.write(b"x" * 40)
        store.keep(path)
        paths.append(path)
    assert not os.path.exists(paths[0]) and os.path.exists(paths[1]) and os.path.exists(paths[2])


def test_store_touch_keeps_recent(tmp_path):
    store = Store(str(tmp_path / "kb"), cache_limit=100)
    a, b, c = (store.cache_path(k, ".png") for k in "abc")
    for path in (a, b):
        with open(path, "wb") as f:
            f.write(b"x" * 40)
        store.keep(path)
    store.touch(a)
    with open(c, "wb") as f:
        f.write(b"x" * 40)
    store.keep(c)
    assert os.path.exists(a) and not os.path.exists(b)


def test_store_refuses_digest_over_budget(tmp_path):
    store = Store(str(tmp_path / "kb"), digest_limit=100)
    assert store.room_for_digest(60)
    store.add_digest("abc", 60)
    assert not store.room_for_digest(60)
    assert store.digest_path("abc").endswith("abc.json")


def test_store_close_removes_everything(tmp_path):
    store = Store(str(tmp_path / "kb"))
    with open(store.cache_path("k", ".pdf"), "wb") as f:
        f.write(b"x")
    store.close()
    assert not (tmp_path / "kb").exists()


def test_index_file_counts_against_the_digest_budget(tmp_path):
    store = Store(str(tmp_path / "kb"), digest_limit=1_000)
    assert store.room_for_digest(600)
    with open(store.index_path, "wb") as f:
        f.write(b"x" * 500)
    assert not store.room_for_digest(600)


def test_make_room_evicts_for_a_file_in_flight(tmp_path):
    store = Store(str(tmp_path / "kb"), cache_limit=100)
    kept = store.cache_path("a", ".pdf")
    with open(kept, "wb") as f:
        f.write(b"x" * 60)
    store.keep(kept)
    assert store.make_room(70) and not os.path.exists(kept)
    assert not store.make_room(101)


def test_cache_path_keeps_the_suffix(tmp_path):
    store = Store(str(tmp_path / "kb"))
    assert store.cache_path("x" * 300, ".pdf").endswith(".pdf")
    assert store.cache_path("a b/c", ".png").endswith("a_b_c.png")
