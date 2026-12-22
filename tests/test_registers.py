"""Finding a register of requirements among the tables read back from the deliverables, whatever its file is called."""

from ple import registers
from ple.readback import Content, Table, content_of
from tests.digest_files import xlsx_sheets
from tests.files import make_zip

HEADER = "no,source document,paragraph,requirement,limit"
ROWS = [
    "Q1,QX-100 Rev 2,4.2,Keep the pump room above the flood line,2.1 m",
    "Q2,QX-100 Rev 2,4.3,Provide two drain points,2",
    "Q3,Vendor sheet QV-7,p. 3,Do not exceed the casing pressure,10 bar",
]


def grid(*lines: str) -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(line.split(",")) for line in lines)


def test_a_register_in_a_package_is_found_with_the_documents_it_cites():
    data = make_zip({"list.csv": "\n".join([HEADER, *ROWS]).encode(), "notes.md": b"# QX notes\n"})
    found = registers.find({"/app/out/package.zip": content_of("zip", data)})
    assert [r.name for r in found] == ["package.zip: list.csv"]
    assert found[0].header == tuple(HEADER.split(","))
    assert len(found[0].rows) == 3 and found[0].rows[2][2] == "p. 3"
    assert found[0].cited == (("QX-100 Rev 2", 2), ("Vendor sheet QV-7", 1))


def test_title_rows_above_the_header_are_passed_over():
    sheet = Table("Matrix", grid("QX yard,,,,", "Issued for check,,,,", HEADER, *ROWS))
    found = registers.find({"/app/matrix.xlsx": Content(tables=(sheet,))})
    assert found[0].name == "matrix.xlsx: Matrix"
    assert found[0].header[0] == "no" and len(found[0].rows) == 3


def test_labels_above_the_header_are_passed_over():
    sheet = Table("", grid("Requirement source:,QX yard,,,", "Date,1 May,,,", HEADER, *ROWS))
    assert len(registers.find({"/app/r.csv": Content(tables=(sheet,))})[0].rows) == 3


def test_a_row_of_an_ordinary_table_is_not_taken_for_a_header():
    finishes = grid("mark,item,finish,remark", "B1,Beam,Mill standard finish,Meets the deflection requirement")
    rooms = grid("room,load,basis,note", "101,4.2 kW,Design standard,Cooling requirement from owner")
    tables = (Table("finishes", finishes), Table("rooms", rooms))
    assert registers.find({"/app/schedules.xlsx": Content(tables=tables)}) == []


def test_a_register_of_two_columns_is_found():
    table = Table("", grid("Requirement,Source", "Two drains,QX-100 4.3"))
    assert registers.find({"/app/r.csv": Content(tables=(table,))})[0].cited == (("QX-100 4.3", 1),)


def test_a_workbook_read_from_its_file_is_found():
    data = xlsx_sheets({"Register": [HEADER.split(","), ROWS[0].split(",")]})
    found = registers.find({"/app/q.xlsx": content_of("xlsx", data)})
    assert [(r.name, len(r.rows)) for r in found] == [("q.xlsx: Register", 1)]


def test_a_header_with_no_rows_is_still_a_register():
    found = registers.find({"/app/r.csv": Content(tables=(Table("", grid(HEADER)),))})
    assert found[0].name == "r.csv" and found[0].rows == () and found[0].cited == ()


def test_blank_rows_do_not_count():
    found = registers.find({"/app/r.csv": Content(tables=(Table("", grid(HEADER, ",,,,", ROWS[0])),))})
    assert len(found[0].rows) == 1


def test_the_source_column_is_used_without_a_document_column():
    table = Table("", grid("constraint,source,limit", "Two drains,QX-100 4.3,2"))
    assert registers.find({"/app/r.csv": Content(tables=(table,))})[0].cited == (("QX-100 4.3", 1),)


def test_other_tables_are_not_registers():
    schedule = Table("", grid("tag,size,ruling clause,from document", "QP-1,50 mm,4.2,QX-100"))
    plain = Table("", grid("requirement,owner", "Two drains,Site"))  # names no source
    empty = Table("", ())
    assert registers.find({"/app/s.csv": Content(tables=(schedule, plain, empty))}) == []
