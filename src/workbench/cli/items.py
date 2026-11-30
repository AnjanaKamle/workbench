"""Quick edits of one project or learning path item: set, add, focus."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer

from workbench import commitmsg, edits
from workbench.agents.hooks import get_repo_focus, set_repo_focus
from workbench.cli._common import EntityKind, _check_input, _fail, _quick_edit, entity_scope

app = typer.Typer()


def _split_ids(value: str | None) -> list[str] | None:
    """Parse a comma-separated id list option; None when the option was not given."""
    if value is None:
        return None
    return [part.strip() for part in value.split(",") if part.strip()]


def _check_status_for(kind: EntityKind, status: str) -> None:
    """Learning paths have no parked status (raised inside the edit, once the kind is known)."""
    if kind == "learning" and status not in edits.LEARNING_ITEM_STATUSES:
        raise edits.EditError(
            f"Invalid status for a learning path item: {status!r} "
            f"(expected one of {', '.join(edits.LEARNING_ITEM_STATUSES)}; learning has no parked)",
            status_code=400,
        )


@app.command("set")
def cmd_set(
    entity_id: str = typer.Argument(..., help="Project or learning path id"),
    item_id: str = typer.Argument(
        ..., help="Phase/topic/component or learning topic/subtopic id (any depth)"
    ),
    status: str | None = typer.Option(
        None,
        "--status",
        help="not_started, in_progress, done or parked (learning paths: no parked)",
    ),
    name: str | None = typer.Option(None, "--name", help="New display name"),
    summary: str | None = typer.Option(None, "--summary", help="Summary (empty clears it)"),
    notes: str | None = typer.Option(
        None, "--notes", help="Notes, replaced whole (empty clears them)"
    ),
    depends_on: str | None = typer.Option(
        None,
        "--depends-on",
        help=(
            "Comma-separated component (or learning subtopic) ids this needs first, "
            "replaced whole (empty clears)"
        ),
    ),
) -> None:
    """Quick update of one item of a project or learning path: status and/or text fields,
    committed and pushed. The id is looked up as a project first, then as a learning path."""
    fields = {
        k: v for k, v in (("name", name), ("summary", summary), ("notes", notes)) if v is not None
    }
    deps = _split_ids(depends_on)
    if status is None and not fields and deps is None:
        _fail("give at least one of --status, --name, --summary, --notes, --depends-on.")
    _check_input(lambda: edits.require_slug(entity_id, "project or learning path id"))
    _check_input(lambda: edits.require_slug(item_id, "item id"))
    if status is not None:
        _check_input(lambda: edits.require_status(status, edits.PHASE_STATUSES))
    if name is not None and not name.strip():
        _fail("--name cannot be empty.")
    described = dict(fields)
    if deps is not None:
        described["depends_on"] = deps
    what = commitmsg.describe_item_change(status=status, fields=described)
    # Parents that followed their parts (edits.roll_up_*), named in the commit and the output
    rolled: edits.RollUp = []

    def mutate(doc: Any, kind: EntityKind) -> None:
        if kind == "learning":
            if status is not None:
                _check_status_for(kind, status)
                rolled[:] = edits.set_learning_item_status(doc, entity_id, item_id, status)
            if fields:
                edits.set_learning_item_fields(doc, entity_id, item_id, fields)
            if deps is not None:
                edits.set_learning_item_dependencies(doc, entity_id, item_id, deps)
            return
        if status is not None:
            rolled[:] = edits.set_project_item_status(doc, entity_id, item_id, status)
        if fields:
            edits.set_project_item_fields(doc, entity_id, item_id, fields)
        if deps is not None:
            edits.set_project_item_dependencies(doc, entity_id, item_id, deps)

    _, sha, _kind = _quick_edit(
        "set",
        entity_id,
        mutate,
        lambda _r, kind: commitmsg.build_message(
            "update", what + edits.describe_roll_up(rolled), entity_scope(kind, entity_id, item_id)
        ),
    )
    set_repo_focus(Path.cwd(), f"{entity_id}/{item_id}")
    if sha is None:
        typer.echo(f"Unchanged {entity_id}/{item_id}: {what} (already recorded)")
    else:
        typer.echo(
            f"Updated {entity_id}/{item_id}: {what}{edits.describe_roll_up(rolled)} ({sha[:8]})"
        )


@app.command("add")
def cmd_add(
    entity_id: str = typer.Argument(..., help="Project or learning path id"),
    under: str | None = typer.Option(
        None,
        "--under",
        help=(
            "Phase/topic/component, or learning topic/subtopic, to add under "
            "(omit for a new phase/topic)"
        ),
    ),
    name: str = typer.Option(..., "--name", help="Display name of the new item"),
    new_id: str | None = typer.Option(None, "--id", help="Explicit id (default: slug of name)"),
    status: str = typer.Option(
        "not_started",
        "--status",
        help="not_started, in_progress, done or parked (learning paths: no parked)",
    ),
    summary: str = typer.Option("", "--summary", help="What it is and why it is needed"),
    notes: str = typer.Option("", "--notes", help="Current state / next step"),
    depends_on: str | None = typer.Option(
        None,
        "--depends-on",
        help="Comma-separated component (or learning subtopic) ids this needs first",
    ),
) -> None:
    """Quick add of an item under an item, or of a new phase/topic, in a project or learning
    path; prints the new id. The id is looked up as a project first, then as a learning path."""
    _check_input(lambda: edits.require_slug(entity_id, "project or learning path id"))
    if under is not None:
        _check_input(lambda: edits.require_slug(under, "--under id"))
    if new_id is not None:
        _check_input(lambda: edits.require_slug(new_id, "--id"))
    _check_input(lambda: edits.require_status(status, edits.PHASE_STATUSES))
    if not name.strip():
        _fail("--name cannot be empty.")

    def mutate(doc: Any, kind: EntityKind) -> tuple[str, str]:
        add = edits.add_project_item
        if kind == "learning":
            _check_status_for(kind, status)
            add = edits.add_learning_item
        return add(
            doc,
            entity_id,
            parent_id=under,
            name=name,
            item_id=new_id,
            status=status,
            summary=summary,
            notes=notes,
            depends_on=_split_ids(depends_on),
        )

    def message(result: tuple[str, str], kind: EntityKind) -> str:
        added, label = result
        if under is None:
            return commitmsg.build_message(
                "update", f"add {label} {added}", entity_scope(kind, entity_id)
            )
        return commitmsg.build_message(
            "update", f"add {added}", entity_scope(kind, entity_id, under)
        )

    (added, label), sha, _kind = _quick_edit("add", entity_id, mutate, message)
    # The focus stays on the item being worked on: the parent, or the new phase/topic itself.
    set_repo_focus(Path.cwd(), f"{entity_id}/{under or added}")
    where = f"under {under}" if under else f"as a new {label}"
    typer.echo(f"Added {entity_id}/{added} {where} ({(sha or '')[:8]})")


@app.command("focus")
def cmd_focus(
    set_to: str | None = typer.Option(
        None,
        "--set",
        help="<id> or <id>/<item> (project or learning path) to focus on in this repo",
    ),
    clear: bool = typer.Option(False, "--clear", help="Clear this repo's focus"),
) -> None:
    """Show, set or clear the item this git repo is currently working on (used in hook reminders)."""
    if set_to is not None and clear:
        _fail("use either --set or --clear, not both.")
    cwd = Path.cwd()
    if set_to is not None:
        parts = set_to.strip("/").split("/")
        if len(parts) > 2:
            _fail("--set takes <id> or <id>/<item> (a project or learning path id).")
        _check_input(lambda: edits.require_slug(parts[0], "project or learning path id"))
        if len(parts) == 2:
            _check_input(lambda: edits.require_slug(parts[1], "item id"))
        focus = "/".join(parts)
        if not set_repo_focus(cwd, focus):
            typer.echo("Not in a git repository with commits; focus is per repo, nothing set.")
            return
        typer.echo(f"Focus set to {focus}")
        return
    if clear:
        if not set_repo_focus(cwd, None):
            typer.echo("Not in a git repository with commits; focus is per repo, nothing to clear.")
            return
        typer.echo("Focus cleared.")
        return
    in_repo, focus = get_repo_focus(cwd)
    if not in_repo:
        typer.echo("Not in a git repository with commits; focus is per repo.")
    elif focus:
        typer.echo(f"Focus: {focus}")
    else:
        typer.echo("No focus set for this repo.")
