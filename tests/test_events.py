import json

from gamemaster import events
from gamemaster.errors import GameMasterError


def lines(capsys):
    return [json.loads(l) for l in capsys.readouterr().out.splitlines()]


def test_stage_line_with_a_percentage():
    got = events.parse_stage("[19:45:47] [3/6] shader split · splitting: 92%, 171,552/186,583 files, 0:31 · ETA 0:02")
    assert got == {"index": 3, "total": 6, "name": "shader split", "percent": 92, "done": False}


def test_stage_line_without_a_percentage():
    got = events.parse_stage("[19:49:49] [6/6] IPA pack · packing …")
    assert got == {"index": 6, "total": 6, "name": "IPA pack", "percent": None, "done": False}


def test_a_finished_stage_is_done_at_100_percent():
    got = events.parse_stage("[19:45:54] ✓ [3/6] shader split (0:38): 42,847 shaders")
    assert got == {"index": 3, "total": 6, "name": "shader split", "percent": 100, "done": True}


def test_stage_name_stops_at_the_ellipsis():
    assert events.parse_stage("[19:45:15] [1/5] unpack v131072 …")["name"] == "unpack v131072"


def test_lines_without_a_stage_are_not_stages():
    for text in ("app name: Ocarina of Time; version: 1.1.1", "", "[RED] something", "building the IPA → /x/y.ipa"):
        assert events.parse_stage(text) is None


def test_json_sink_prints_one_object_per_line(capsys):
    sink = events.Sink(True)
    sink.event("hello", n=1)
    assert lines(capsys) == [{"event": "hello", "n": 1}]


def test_json_sink_line_also_emits_the_stage(capsys):
    events.Sink(True).line("[19:45:47] [3/6] shader split · splitting: 50%")
    got = lines(capsys)
    assert [e["event"] for e in got] == ["line", "stage"]
    assert got[0]["text"].startswith("[19:45:47]") and got[1]["percent"] == 50


def test_json_sink_line_turns_a_marked_error_into_an_error_event(capsys):
    events.Sink(True).line("gamemaster-error: no_xcode_account: add your Apple ID")
    got = lines(capsys)
    assert {"event": "error", "code": "no_xcode_account", "message": "add your Apple ID"} in got


def test_plain_sink_prints_text_and_errors_to_stderr(capsys):
    sink = events.Sink(False)
    sink.line("hello")
    sink.error("x", "boom")
    out = capsys.readouterr()
    assert out.out == "hello\n" and out.err == "error: boom\n"
    sink.event("ignored", a=1)
    assert capsys.readouterr().out == ""


def test_many_threads_never_break_a_line(capsys):
    import threading
    sink = events.Sink(True)

    def spam(n):
        for i in range(200):
            sink.event("tick", who=n, i=i)
            sink.line(f"line {n} {i}")
    threads = [threading.Thread(target=spam, args=(n,)) for n in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(lines(capsys)) == 4 * 200 * 2           # every line is whole JSON: none interleaved mid-line


def test_plain_sink_hides_the_error_marker(capsys):
    events.Sink(False).line("gamemaster-error: no_xcode_account: add your Apple ID")
    assert capsys.readouterr().out == ""


def test_error_codes_default_and_custom():
    assert GameMasterError("m").code == "error"
    assert GameMasterError("m", code="no_metal").code == "no_metal"
    assert str(GameMasterError("m", code="c")) == "m"
