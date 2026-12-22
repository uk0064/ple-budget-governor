"""Sub-agents: a question answered in a conversation of its own, with only the reading tools."""

from tests.sse import chat_sse
from tests.test_e2e_guard import run_scripted


def project(tmp_path):
    root = tmp_path / "work"
    (root / "specs").mkdir(parents=True)
    (root / "specs" / "pumps.txt").write_text("Duty point for pump QX-7: rated head 12 m.\n")
    return root


async def test_a_delegated_question_returns_a_compact_answer(tmp_path):
    root = project(tmp_path)
    target = root / "output" / "r.csv"
    turns = [
        chat_sse(tool_call=("delegate", {"question": "What head is pump QX-7 rated for?"})),
        chat_sse(tool_call=("read_file", {"path": str(root / "specs" / "pumps.txt")})),
        chat_sse(text="Rated head 12 m (specs/pumps.txt)."),
        chat_sse(tool_call=("write_file", {"path": str(target), "content": "head_m\n12\n"})),
        chat_sse(text="done"),
    ]
    result, model, _ = await run_scripted(tmp_path, turns, f"Write `{target}`.")
    assert result.final_message.startswith("done")
    helper = model.requests[1]["messages"]
    assert [m["role"] for m in helper] == ["system", "user"] and "What head is pump QX-7" in helper[1]["content"]
    main = model.requests[3]["messages"]
    assert main[-1]["content"].startswith("sub-agent answer:\nRated head 12 m (specs/pumps.txt).")
    assert "Duty point for pump QX-7" not in str(main)  # what the helper read stays in its own conversation


async def test_a_sub_agent_cannot_write(tmp_path):
    root = project(tmp_path)
    stray = root / "output" / "stray.txt"
    turns = [
        chat_sse(tool_call=("delegate", {"question": "Note the pump head somewhere."})),
        chat_sse(tool_call=("write_file", {"path": str(stray), "content": "x"})),
        chat_sse(text="I could only read."),
        chat_sse(text="done"),
    ]
    _, model, _ = await run_scripted(tmp_path, turns, "Report the pump head.", env={"PLE_OFF": "nudge"})
    assert not stray.exists()
    refusal = model.requests[2]["messages"][-1]["content"]
    assert refusal.startswith("error: write_file is not available to the sub-agent")


async def test_subagents_off_offers_no_delegate_tool(tmp_path):
    project(tmp_path)
    _, model, _ = await run_scripted(
        tmp_path, [chat_sse(text="done")], "Report the pump head.", env={"PLE_OFF": "nudge,subagents"}
    )
    assert "delegate" not in [t["function"]["name"] for t in model.requests[0]["tools"]]


class Session:
    workdir = "/work"


class Spend:
    priced, limit_usd, spent_usd = True, 1.0, 0.0
    estimates = 0

    def add_estimate(self, tokens):
        self.estimates += tokens


async def test_a_failed_side_call_gives_no_answer_and_the_loop_goes_on():
    from ple import sidecall, subagent

    async def stream(messages, choice, reserve, head):
        raise RuntimeError("endpoint refused")

    async def report(reply):
        raise AssertionError("nothing to report")

    session = Session()
    sidecall.bind(session, stream, report, Spend(), lambda: 60.0)
    assert await sidecall.ask(session, [{"role": "user", "content": "q"}]) is None
    answer = await subagent.delegate(session, {"question": "Which pump?"}, run_tool=None)
    assert answer.startswith("sub-agent: no answer")


async def test_no_side_call_once_most_of_the_cap_is_spent():
    from ple import sidecall

    calls = []

    async def stream(messages, choice, reserve, head):
        calls.append(choice)

    session, spend = Session(), Spend()
    spend.spent_usd = 0.95
    sidecall.bind(session, stream, None, spend, lambda: 60.0)
    assert await sidecall.ask(session, [{"role": "user", "content": "q"}]) is None and calls == []


async def test_no_side_call_whose_prompt_alone_would_pass_the_line():
    from ple import budget, sidecall

    calls = []

    async def stream(messages, choice, reserve, head):
        calls.append(choice)
        return Reply()

    session, spend = Session(), budget.Spend("gemini-4-neon", 2.75)
    spend.spent_usd = 0.85 * 2.75
    sidecall.bind(session, stream, None, spend, lambda: 60.0)
    long = [{"role": "user", "content": "QX feeder table row. " * 40_000}]  # about 200k tokens, $0.60 at $3/M
    assert await sidecall.ask(session, long) is None and calls == []
    assert await sidecall.ask(session, [{"role": "user", "content": "q"}]) is not None and calls == ["none"]


class Reply:
    usage = None


def test_a_bound_session_is_freed_when_its_trial_ends():
    import gc
    import weakref

    from ple import sidecall

    class Agent:
        def __init__(self, session):
            self.session, self.finish_margin = session, 60.0

        async def stream(self, messages, choice, reserve, head):
            return Reply()

        async def report(self, reply):
            return None

        def run(self):  # as the loop binds itself when it starts
            sidecall.bind(self.session, self.stream, self.report, Spend(), lambda: self.finish_margin)

    session = Session()
    agent = Agent(session)
    agent.run()
    gone = weakref.ref(session)
    del session, agent
    gc.collect()
    assert gone() is None
