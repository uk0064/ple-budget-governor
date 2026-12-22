"""The source check: identifiers, quotations and numbers in a deliverable that no project file holds."""

from ple import domain, kb, provenance
from ple.provenance import Corpus, claims


class FakeTrial:
    instruction = "Write the feeder note."


def fake_corpus(texts, unread=0):
    same = (dict(texts), unread)  # the index gives the same object back while it is unchanged

    async def corpus(session, wait_sec=0):
        return same

    return corpus


SOURCES = {
    "input/panel.txt": "Panel DP-2 feeds AHU-1 over 1,250 m of cable rated 63 A. Licence LIC-20417 applies.",
    "input/spec.txt": 'Clause 7.3.2 says "the feeder shall be sized for the full connected load" in all cases.',
}


def unsourced(text, sources=SOURCES):
    return provenance.unsourced(claims(text), Corpus(sources))


def test_an_invented_licence_number_is_reported():
    found = unsourced("Work under licence LIC-48213 at panel DP-2.")
    assert found.ids == ["LIC-48213"]


def test_an_identifier_copied_with_other_dashes_matches():
    found = unsourced("Panel DP‑2 and unit AHU 1 and licence LIC20417.")
    assert found.ids == []


def test_numbers_match_across_separators_and_trailing_zeros():
    found = unsourced("The run is 1250.0 m; another is 1,320 m and the load is 41.5 kW.")
    assert [n for n, _ in found.numbers] == ["1,320", "41.5"]
    assert "1,320 m and the load" in found.numbers[0][1]


def test_a_number_with_a_unit_is_a_number():
    got = claims("Breaker 63A, cable 4mm2, run 120m.")
    assert got.ids == []
    assert [n for n, _ in got.numbers] == ["120"]


def test_a_short_quotation_is_ignored():
    got = claims('He said "go ahead" and the spec says "the feeder shall be sized for the full connected load".')
    assert got.quotes == ["the feeder shall be sized for the full connected load"]
    assert unsourced('The spec says "the feeder shall be sized for the full connected load".').quotes == []
    assert unsourced('The spec says "every feeder is sized at 125 percent".').quotes == [
        "every feeder is sized at 125 percent"
    ]


def test_a_clause_number_is_checked():
    assert unsourced("Per clause 7.3.2 the feeder is sized for the load.").ids == []
    assert unsourced("Per clause 9.4.1 the feeder is sized for the load.").ids == ["9.4.1"]


def test_years_file_names_and_short_numbers_are_left_alone():
    got = claims("Issued 2026 in report_v2.docx after 12 checks, see sheet E-101.pdf.")
    assert got.ids == [] and got.numbers == []


def test_the_instruction_counts_as_a_source():
    found = provenance.unsourced(claims("Project QX-77 as asked."), Corpus({**SOURCES, "instruction": "Job QX-77."}))
    assert found.ids == []


def test_internal_record_ids_in_a_deliverable_are_reported():
    assert provenance.record_ids("Per [R1] and K8, see D2; ignore R12 and SK8.", {"R1", "K8", "D2", "C4"}) == [
        "R1",
        "K8",
        "D2",
    ]


def test_the_note_names_the_file_and_the_unread_count():
    found = unsourced('Licence LIC-48213; "every feeder is sized at 125 percent"; 1,320 m.')
    lines = provenance.lines_for("report.docx", found, numbers_seen=2, unread=3)
    text = "\n".join(lines)
    assert "report.docx" in text and "LIC-48213" in text and "every feeder is sized" in text
    assert "2 of 2 numbers" in text and "(3 files unread)" in text


def test_a_number_run_together_with_its_unit_is_read_whole():
    assert [n for n, _ in claims("Cable 12.75mm2 at 123.45kW, then 125.5.").numbers] == ["12.75", "123.45", "125.5"]


def test_dates_and_heading_numbers_are_not_numbers():
    assert claims("Issued 14.12.2026 as rev 1.2.3.").numbers == []
    assert claims("## 3.2 Results\n\nThe load is fine.").numbers == []


async def test_items_past_the_caps_are_raised_later(monkeypatch):
    ids = [f"QX-{n:03d}" for n in range(25)]
    session = FakeTrial()
    monkeypatch.setattr(kb, "corpus", fake_corpus({"spec.txt": "Panel DP-2."}))
    first = await provenance.findings(session, {"/w/r.md": " ".join(ids)})
    second = await provenance.findings(session, {"/w/r.md": " ".join(ids)})
    assert "QX-009" in first[0] and "QX-010" not in first[0]
    assert "QX-010" in second[0] and "QX-019" in second[0] and "QX-009" not in second[0]


async def test_record_ids_are_raised_once_and_not_when_the_project_holds_them(monkeypatch):
    session = FakeTrial()
    monkeypatch.setattr(kb, "corpus", fake_corpus({"spec.txt": "Column C3 carries the roof."}))
    monkeypatch.setattr(domain, "record_ids", lambda s: {"C3", "D2", "R1"})
    first = await provenance.findings(session, {"/w/r.md": "Per D2 and R1, column C3 is fine."})
    second = await provenance.findings(session, {"/w/r.md": "Per D2 and R1, column C3 is fine."})
    assert [line for line in first if "record IDs" in line] == [
        "/w/r.md: remove the harness's record IDs (D2, R1); a reader of the deliverable has no records."
    ]
    assert not [line for line in second if "record IDs" in line]


async def test_the_corpus_is_built_once_per_index_state(monkeypatch):
    session = FakeTrial()
    monkeypatch.setattr(kb, "corpus", fake_corpus({"spec.txt": "Panel DP-2."}))
    built = []
    real = provenance.Corpus
    monkeypatch.setattr(provenance, "Corpus", lambda *a, **k: built.append(1) or real(*a, **k))
    await provenance.findings(session, {"/w/r.md": "Panel DP-9."})
    await provenance.findings(session, {"/w/r.md": "Panel DP-8."})
    assert len(built) == 1
