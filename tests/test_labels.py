"""Failure labels for the points a run lost, from a cheap model, and the sample checked by hand."""

import json

from eval import labels
from tests.model_server import ScriptedModel
from tests.test_report import run_of

SPLITS = {
    "held_out": ["quay-wall-check"],
    "disciplines": dict.fromkeys(["pump-schedule", "feeder-table", "panel-board", "quay-wall-check"], "Electrical"),
}


def completion(text):
    body = {
        "id": "x",
        "object": "chat.completion",
        "created": 0,
        "model": "m",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }
    return 200, json.dumps(body).encode()


async def test_failure_labels_come_from_the_model_and_a_hand_sample_is_drawn(tmp_path):
    run = run_of(
        tmp_path / "r1",
        [
            ("pump-schedule", 1.0, ["harness: QX all done"], 1),
            ("feeder-table", 0.0, ["harness: ple: stop: 100%"], 0),
            ("panel-board", 0.5, ["harness: QX wrote the table in kW where the task asked for kVA"], 1),
            ("quay-wall-check", 0.0, ["harness: QX held out"], 0),
        ],
    )
    turns = [
        completion('{"label": "timeout or early stop", "why": "the spend cap ended it"}'),
        completion('Here: {"label": "a label of its own", "why": "?"}'),
    ]
    async with ScriptedModel(turns).serving() as model:
        found = await labels.label_run(run, model="m", base_url=model.base_url, api_key="x", splits=SPLITS)
    assert {r["task"]: r["label"] for r in found} == {
        "feeder-table": "timeout or early stop",
        "panel-board": "unlabelled",
    }
    assert len(model.requests) == 2  # neither the task that lost no points nor the held-out one is sent
    system = model.requests[0]["messages"][0]["content"]
    assert all(name in system for name in labels.LABELS) and len(labels.LABELS) == 8
    assert "score 0.000" in model.requests[0]["messages"][1]["content"]
    assert "harness: ple: stop: 100%" in model.requests[0]["messages"][1]["content"]
    assert json.loads((run / "labels.json").read_text()) == found
    sample = (run / "labels-sample.md").read_text().splitlines()
    assert sample[0].startswith("| task | label | why | right? |")
    assert len(sample) == 2 + 2 and labels.SAMPLE == 20
