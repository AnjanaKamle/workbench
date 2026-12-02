/**
 * Calendar details ("Properties") of a project or learning path that is on the calendar: when its
 * study blocks happen, plus an optional location and description. The time is required.
 * They are written to its upcoming events, and read back from the calendar after a change there.
 */
import { useState } from "react";
import type { CalendarProperties } from "@workbench-core";
import { Dialog } from "./Editing";

const DAYS = [
  ["mon", "Mon"],
  ["tue", "Tue"],
  ["wed", "Wed"],
  ["thu", "Thu"],
  ["fri", "Fri"],
  ["sat", "Sat"],
  ["sun", "Sun"],
] as const;

export function CalendarPropertiesDialog({
  subject,
  initial,
  saveLabel,
  onSave,
  onClose,
}: {
  subject: string;
  initial?: CalendarProperties;
  saveLabel: string;
  onSave: (properties: CalendarProperties) => void;
  onClose: () => void;
}) {
  const [start, setStart] = useState(initial?.start ?? "");
  const [end, setEnd] = useState(initial?.end ?? "");
  const [days, setDays] = useState<string[]>(initial?.days ?? []);
  const [location, setLocation] = useState(initial?.location ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const valid = start !== "" && end !== "" && end > start;

  return (
    <Dialog
      title={`Properties of “${subject}”`}
      testId="calendar-properties-dialog"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="edit-btn" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="edit-btn primary"
            data-testid="save-calendar-properties"
            disabled={!valid}
            onClick={() => onSave({ start, end, days, location, description })}
          >
            {saveLabel}
          </button>
        </>
      }
    >
      <div className="calendar-props">
        <div className="calendar-props-row">
          <label>
            <span>Starts</span>
            <input
              type="time"
              className="edit-input"
              data-testid="calendar-start"
              value={start}
              onChange={(e) => setStart(e.target.value)}
            />
          </label>
          <label>
            <span>Ends</span>
            <input
              type="time"
              className="edit-input"
              data-testid="calendar-end"
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
        </div>
        {start !== "" && end !== "" && end <= start && (
          <p className="dialog-error">The end must be after the start.</p>
        )}
        <fieldset className="calendar-props-days">
          <legend>Repeat on</legend>
          {DAYS.map(([key, label]) => (
            <button
              key={key}
              type="button"
              aria-pressed={days.includes(key)}
              className="calendar-day"
              onClick={() =>
                setDays((d) => (d.includes(key) ? d.filter((x) => x !== key) : [...d, key]))
              }
            >
              {label}
            </button>
          ))}
        </fieldset>
        <label>
          <span>Location</span>
          <input
            type="text"
            className="edit-input"
            data-testid="calendar-location"
            placeholder="Optional"
            maxLength={200}
            value={location}
            onChange={(e) => setLocation(e.target.value)}
          />
        </label>
        <label>
          <span>Description</span>
          <textarea
            className="edit-input multiline"
            data-testid="calendar-description"
            placeholder="Optional"
            maxLength={1000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>
        <p className="dialog-text muted">
          Applied to upcoming events Claude created for it. The days are what Claude uses when you
          ask it to schedule. If you change an event in your calendar, the change shows here after
          the next sync.
        </p>
      </div>
    </Dialog>
  );
}
