/**
 * "Add to calendar" in a project or learning path header. Only shown when the server has a
 * calendar set up. Turning it off asks first, because upcoming events get removed.
 */
import { useState } from "react";
import { useWorkbench, pendingKeys } from "@workbench-core";
import { Dialog } from "./Editing";

export function CalendarToggle({ id, subject }: { id: string; subject: string }) {
  const wb = useWorkbench();
  const [confirming, setConfirming] = useState(false);
  const on = wb.snapshot.calendar?.entries[id];
  if (on === undefined) return null;
  const busy = wb.isPending(pendingKeys.calendarEntry(id));

  return (
    <>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={`Add ${subject} to calendar`}
        className="calendar-toggle"
        data-testid={`calendar-toggle-${id}`}
        disabled={busy}
        onClick={() => (on ? setConfirming(true) : void wb.setCalendarEntry(id, true))}
      >
        <span>Add to calendar</span>
        <span className={on ? "settings-switch is-on" : "settings-switch"} aria-hidden="true">
          <span className="settings-switch-knob" />
        </span>
      </button>
      {confirming && (
        <Dialog
          title={`Take “${subject}” off your calendar?`}
          testId="calendar-off-dialog"
          onClose={() => setConfirming(false)}
          footer={
            <>
              <button type="button" className="edit-btn" onClick={() => setConfirming(false)}>
                Cancel
              </button>
              <button
                type="button"
                className="edit-btn danger"
                data-testid="confirm-calendar-off"
                onClick={() => {
                  setConfirming(false);
                  void wb.setCalendarEntry(id, false);
                }}
              >
                Turn off
              </button>
            </>
          }
        >
          <p className="dialog-text">
            Upcoming study events that Claude created for it will be removed at the next calendar
            sync. Past events and events you added yourself stay.
          </p>
        </Dialog>
      )}
    </>
  );
}
