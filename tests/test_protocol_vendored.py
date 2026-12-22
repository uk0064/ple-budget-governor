"""The fake evaluator's protocol module must stay identical to the official kit's."""

from pathlib import Path

import pytest

SOURCE = Path("../ple-official/kit/protocol.py")
VENDORED = Path("devtools/fake_eval/protocol.py")
PROVENANCE_PREFIX = "# Vendored verbatim from google-research/ple"


@pytest.mark.skipif(not SOURCE.exists(), reason="official kit clone not present")
def test_vendored_protocol_matches_source():
    vendored = [line for line in VENDORED.read_text().splitlines() if not line.startswith(PROVENANCE_PREFIX)]
    assert vendored == SOURCE.read_text().splitlines()
