import json

from ple.profiles import load, settings_for


def profile(**overrides):
    return {
        "effort_levels": {},
        "token_limit_param": None,
        "max_output_tokens": None,
        "context_window": None,
    } | overrides


def write(tmp_path, data):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(data))
    return str(path)


def test_rejected_effort_steps_down_to_the_highest_accepted(tmp_path):
    path = write(tmp_path, {"m": profile(effort_levels={"max": "rejected: x", "xhigh": "ok", "high": "ok"})})
    assert settings_for("m", "max", 32000, path).effort == "xhigh"


def test_no_accepted_effort_sends_none(tmp_path):
    path = write(tmp_path, {"m": profile(effort_levels={"high": "rejected: x", "low": "rejected: x"})})
    assert settings_for("m", "high", 32000, path).effort is None


def test_unknown_effort_is_left_alone(tmp_path):
    path = write(tmp_path, {"m": profile(effort_levels={"high": "unknown: 429"})})
    assert settings_for("m", "high", 32000, path).effort == "high"


def test_limits_clamp_the_output_ceiling_and_seed_the_context_window(tmp_path):
    path = write(
        tmp_path, {"m": profile(max_output_tokens=8192, context_window=131072, token_limit_param="max_tokens")}
    )
    s = settings_for("m", "high", 32000, path)
    assert (s.output_ceiling, s.context_window, s.token_limit) == (8192, 131072, "max_tokens")


def test_missing_or_broken_profile_falls_back_to_sample_settings(tmp_path):
    assert settings_for("m", "high", 32000, str(tmp_path / "none.json")) is None
    (tmp_path / "bad.json").write_text("{not json")
    assert settings_for("m", "high", 32000, str(tmp_path / "bad.json")) is None
    assert settings_for("absent", "high", 32000, write(tmp_path, {"m": profile()})) is None
    assert settings_for("m", "high", 32000, write(tmp_path, {"m": profile(effort_levels=["high"])})) is None


def test_a_prefixed_model_name_finds_its_profile(tmp_path):
    path = write(tmp_path, {"gemini-4-neon": profile(context_window=1000)})
    assert settings_for("google-cloud/gemini-4-neon", "high", 32000, path).context_window == 1000


def test_profile_switch_off_ignores_the_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("PLE_OFF", "profile")
    assert settings_for("m", "high", 32000, write(tmp_path, {"m": profile()})) is None


def test_a_large_window_never_raises_the_compaction_point(tmp_path, monkeypatch):
    import serve

    class Session:
        pass

    monkeypatch.setattr(serve, "MODEL", "gemini-4-neon")
    monkeypatch.setattr(serve, "COMPACT_AT_TOKENS", 90_000)
    monkeypatch.setenv("PLE_PROFILES", write(tmp_path, {"gemini-4-neon": profile(context_window=1_048_576)}))
    assert serve.Agent(Session()).compact_at() == 90_000


def test_a_window_smaller_than_the_compaction_point_allows_is_still_seeded(tmp_path):
    path = write(tmp_path, {"m": profile(context_window=131_072)})
    assert settings_for("m", "high", 32000, path, compact_at=150_000).context_window == 131_072
    big = write(tmp_path, {"m": profile(context_window=1_048_576)})
    assert settings_for("m", "high", 32000, big, compact_at=90_000).context_window is None


def test_image_input_is_read_and_checked(tmp_path):
    path = write(tmp_path, {"m": {"image_input": True}})
    assert load("m", path).image_input is True
    assert load("n", write(tmp_path, {"n": {}})).image_input is None
    assert load("bad", write(tmp_path, {"bad": {"image_input": "yes"}})) is None


def test_neon_carries_its_documented_levels():
    from ple import profiles

    levels = profiles.load("gemini-4-neon").effort_levels
    assert [levels[k] for k in ("low", "medium", "high")] == ["documented"] * 3


def test_a_model_that_reasons_harder_when_no_level_is_named_is_sent_none(tmp_path):
    levels = {"high": "documented"}
    path = write(tmp_path, {"m": profile(effort_levels=levels, unset_effort="xhigh")})
    assert settings_for("m", "high", 32000, path).effort is None


def test_an_unset_level_no_higher_than_ours_changes_nothing(tmp_path):
    for unset in ("high", "medium", None):
        path = write(tmp_path, {"m": profile(effort_levels={"high": "ok"}, unset_effort=unset)})
        assert settings_for("m", "high", 32000, path).effort == "high"


def test_a_level_the_run_names_itself_is_sent(tmp_path, monkeypatch):
    path = write(tmp_path, {"m": profile(effort_levels={"medium": "documented"}, unset_effort="xhigh")})
    monkeypatch.setenv("REASONING_EFFORT", "medium")
    assert settings_for("m", "medium", 32000, path).effort == "medium"


def test_a_made_up_unset_level_spoils_the_profile(tmp_path):
    assert settings_for("m", "high", 32000, write(tmp_path, {"m": profile(unset_effort="turbo")})) is None


def test_neon_and_hydrogen_are_left_at_their_own_default():
    from ple import profiles

    for model in ("gemini-4-neon", "gemini-4-hydrogen"):
        assert profiles.load(model).unset_effort == "xhigh"
        assert settings_for(f"google-cloud/{model}", "high", 32000).effort is None
    for model in ("gemini-3.8-flash", "gpt-oss-120b"):
        assert settings_for(f"google-cloud/{model}", "high", 32000).effort == "high"


def test_known_rules_for_opus_and_argon():
    from ple import profiles

    opus = profiles.load("anthropic/claude-opus-5-5")
    assert opus.rejects == frozenset({"temperature", "top_p", "thinking_budget", "forced_tool_choice"})
    asked = {"temperature": 0.2, "top_p": 0.9, "reasoning_effort": "high", "tool_choice": "required"}
    assert profiles.allowed(opus, asked) == {"reasoning_effort": "high"}
    assert profiles.allowed(opus, {"tool_choice": "none", "thinking": {"budget_tokens": 2048}}) == {
        "tool_choice": "none"
    }
    argon = profiles.load("google-cloud/gemini-4-argon")
    assert argon.rejects == frozenset({"thinking_budget"})
    assert profiles.allowed(argon, {"thinking_budget": 1024, "temperature": 1.0}) == {"temperature": 1.0}
    assert profiles.load("gemini-3.8-flash").rejects == frozenset()
