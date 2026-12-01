"""Calendar sync: which titles change, trusting only the tool log, and the server worker."""

from __future__ import annotations

import datetime
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from workbench import calendar_sync as cs
from workbench.agents import updater
from workbench.config import WorkbenchLocalConfig, load_local_config, save_local_config
from workbench.server.app import create_app
from workbench.server.sync import ServerState

CAL = "demo-calendar"
TODAY = datetime.date(2026, 1, 10)
CFG = WorkbenchLocalConfig(calendar_id=CAL, calendar_delay_seconds=60)
SNAPSHOT = {
    "commit": "abc1234",
    "projects": [
        {
            "id": "robot",
            "status": "active",
            "phases": [{"id": "arm", "status": "not_started", "components": []}],
        }
    ],
    "learning": [
        {
            "id": "french",
            "status": "active",
            "topics": [
                {
                    "id": "verbs",
                    "status": "in_progress",
                    "subtopics": [{"id": "past", "status": "done"}],
                }
            ],
        }
    ],
}


def event(event_id, title, tag="french/past", day="2026-01-10", **extra):
    return {
        "id": event_id,
        "summary": title,
        "description": f"Study block\nworkbench: {tag}",
        "organizer": {"self": True},
        "start": {"dateTime": f"{day}T18:00:00+05:30"},
        **extra,
    }


def test_done_refs_includes_nested_items_only_when_done():
    assert cs.done_refs(SNAPSHOT) == {"french/past"}


def test_plan_ticks_finished_and_unticks_reopened():
    events = [
        event("a", "Past tense"),
        event("b", "✅ Arm", tag="robot/arm"),
        event("c", "✅ Past tense"),
        event("d", "Arm", tag="robot/arm"),
    ]
    assert cs.plan_changes(events, {"french/past"}, CAL, TODAY) == [
        cs.Change("a", "✅ Past tense"),
        cs.Change("b", "Arm"),
    ]


@pytest.mark.parametrize(
    "skipped",
    [
        event("a", "Later session", day="2026-01-11"),
        event("a", "Invite", organizer={"email": "someone@example.com"}),
        event("a", "Cancelled", status="cancelled"),
        event("a", "Other item", tag="french/past-perfect"),
        event("a", "No tag", description="french/past"),
    ],
)
def test_plan_leaves_other_events_alone(skipped):
    assert cs.plan_changes([skipped], {"french/past"}, CAL, TODAY) == []


def log_of(*calls, text="OK"):
    """A stream-json log with the given (tool, input, result) calls."""
    lines = []
    for number, (tool, args, result) in enumerate(calls):
        use = {"type": "tool_use", "id": str(number), "input": args}
        use["name"] = CFG.calendar_tool_prefix + tool
        answer = {"type": "tool_result", "tool_use_id": str(number)}
        answer["content"] = [{"type": "text", "text": json.dumps(result)}]
        lines += [{"message": {"content": [use]}}, {"message": {"content": [answer]}}]
    lines.append({"type": "result", "result": text})
    return "\n".join(json.dumps(line) for line in lines)


def list_args():
    return {
        "calendarId": CAL,
        "startTime": "2025-12-27T00:00:00",
        "endTime": "2026-03-11T00:00:00",
        "fullText": "workbench:",
        "pageSize": 250,
    }


def edit_args(event_id="a", title="✅ Past tense"):
    return {"calendarId": CAL, "eventId": event_id, "summary": title, "notificationLevel": "NONE"}


def fake_agent(monkeypatch, *logs):
    commands, queue = [], list(logs)

    def run_agent(command, prompt, timeout_seconds=0):
        commands.append(command)
        return queue.pop(0)

    monkeypatch.setattr(updater, "run_agent", run_agent)
    return commands


def test_sync_reads_then_edits_with_one_tool_each(monkeypatch):
    commands = fake_agent(
        monkeypatch,
        log_of(("list_events", list_args(), {"events": [event("a", "Past tense")]})),
        log_of(("update_event", edit_args(), {"summary": "✅ Past tense"})),
    )
    assert cs.sync(CFG, SNAPSHOT, today=TODAY) == [cs.Change("a", "✅ Past tense")]
    assert "list_events" in commands[0] and "update_event" not in commands[0]
    assert "update_event" in commands[1] and "delete_event" not in commands[1]


@pytest.mark.parametrize(
    "edit_log",
    [
        # The agent only says it worked
        log_of(text="I updated the calendar."),
        # The calendar answers with the old title
        log_of(("update_event", edit_args(), {"summary": "Past tense"})),
        # An edit nobody asked for
        log_of(("update_event", edit_args("zzz"), {"summary": "✅ Past tense"})),
    ],
)
def test_sync_fails_without_proof(monkeypatch, edit_log):
    fake_agent(
        monkeypatch,
        log_of(("list_events", list_args(), {"events": [event("a", "Past tense")]})),
        edit_log,
    )
    with pytest.raises(cs.CalendarSyncError):
        cs.sync(CFG, SNAPSHOT, today=TODAY)


@pytest.mark.parametrize(
    "read_log",
    [
        log_of(text="There are no events."),
        log_of(("list_events", {**list_args(), "calendarId": "another"}, {"events": []})),
        log_of(("list_events", list_args(), {"events": [], "nextPageToken": "more"})),
    ],
)
def test_unproven_or_partial_read_fails(monkeypatch, read_log):
    fake_agent(monkeypatch, read_log)
    with pytest.raises(cs.CalendarSyncError):
        cs.sync(CFG, SNAPSHOT, today=TODAY)


def test_dry_run_never_edits(monkeypatch):
    commands = fake_agent(
        monkeypatch,
        log_of(("list_events", list_args(), {"events": [event("a", "Past tense")]})),
    )
    assert len(cs.sync(CFG, SNAPSHOT, today=TODAY, dry_run=True)) == 1
    assert len(commands) == 1


def test_worker_waits_batches_retries_and_remembers(tmp_path: Path):
    now, runs, failing = [0.0], [], [True]

    def run(cfg, snapshot, today):
        runs.append(now[0])
        if failing[0]:
            raise cs.CalendarSyncError("offline")
        return []

    def worker():
        return cs.CalendarSyncWorker(
            CFG, lambda: SNAPSHOT, tmp_path / "synced", run, lambda: now[0], lambda: TODAY
        )

    first = worker()
    assert not first.tick() and runs == []  # waits for more marks
    now[0] = 61
    assert not first.tick() and len(runs) == 1  # fails
    now[0] = 70
    assert not first.tick() and len(runs) == 1  # not retried at once
    failing[0] = False
    now[0] = 61 + cs.RETRY_SECONDS
    assert first.tick() and len(runs) == 2
    assert not first.tick() and len(runs) == 2  # nothing changed
    restarted = worker()
    restarted.tick()
    now[0] += 61
    assert not restarted.tick() and len(runs) == 2


def test_config_round_trip_and_off_by_default(tmp_path: Path):
    assert load_local_config(home_dir=tmp_path).calendar_id == ""
    save_local_config(CFG, home_dir=tmp_path)
    assert load_local_config(home_dir=tmp_path) == CFG


def test_worker_does_nothing_while_switched_off(tmp_path: Path):
    now, runs, on = [0.0], [], [False]

    def run(cfg, snapshot, today):
        runs.append(now[0])
        return []

    worker = cs.CalendarSyncWorker(
        CFG,
        lambda: SNAPSHOT,
        tmp_path / "synced",
        run,
        lambda: now[0],
        lambda: TODAY,
        enabled=lambda: on[0],
    )
    worker.tick()
    now[0] = 61
    assert not worker.tick() and runs == []
    on[0] = True
    worker.tick()  # catches up after the usual quiet time
    now[0] = 122
    worker.tick()
    assert runs == [122]


def switch_client(tmp_path: Path):
    state = ServerState(remote_url="", state_dir=tmp_path / "state")
    app = create_app(state=state, enable_background_loop=False)
    return TestClient(app)


def post_switch(client, body, headers=None):
    return client.post(
        "/api/calendar/enabled",
        json=body,
        headers={"X-Workbench": "1"} if headers is None else headers,
    )


def test_switch_is_on_by_default_and_remembered(tmp_path: Path):
    save_local_config(CFG)
    with switch_client(tmp_path) as client:
        assert client.get("/api/snapshot").json()["calendar"] == {"enabled": True}
        answer = post_switch(client, {"enabled": False})
        assert answer.json()["snapshot"]["calendar"] == {"enabled": False}
        assert post_switch(client, {"enabled": "no"}).status_code == 400
        assert post_switch(client, {"enabled": True}, headers={}).status_code == 403
    saved = load_local_config()
    assert saved.calendar_save is False and saved.calendar_id == CAL
    with switch_client(tmp_path) as client:
        assert client.get("/api/snapshot").json()["calendar"] == {"enabled": False}


def test_switch_is_hidden_without_a_calendar(tmp_path: Path):
    with switch_client(tmp_path) as client:
        assert "calendar" not in client.get("/api/snapshot").json()
        assert post_switch(client, {"enabled": True}).status_code == 404
