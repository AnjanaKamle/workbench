/**
 * Calendar details ("Properties") of a project or learning path that is on the calendar: when its
 * study blocks happen, plus an optional location and description. The time is required.
 * They are written to its upcoming events, and read back from the calendar after a change there.
 */
import { useRef, useState } from "react";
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

const two = (n: number) => String(n).padStart(2, "0");

/** A date as the date input writes it (the computer's own day, not UTC). */
function isoDate(d: Date): string {
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

const today = () => isoDate(new Date());

/** How far ahead a date may be (kept in step with MAX_YEARS_AHEAD in calendar_choices.py). */
const YEARS_AHEAD = 5;

function latest(): string {
  const d = new Date();
  d.setFullYear(d.getFullYear() + YEARS_AHEAD);
  return isoDate(d);
}

/** A short line for a header: "2 Dec · 18:30–20:00 · Mon Wed" */
export function describeSchedule(p: CalendarProperties): string {
  const [y, m, d] = p.date.split("-").map(Number);
  const day = new Date(y, m - 1, d).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
  });
  const days = p.days.map((x) => x.charAt(0).toUpperCase() + x.slice(1)).join(" ");
  return [day, `${p.start}–${p.end}`, days].filter(Boolean).join(" · ");
}

/**
 * A time on the 24-hour clock: hours 00-23 and minutes 00-59, typed as digits. A key that would
 * make an hour or minute out of range is ignored. Reports "HH:MM", or "" until both are complete.
 */
function TimeField({
  label,
  testId,
  value,
  onChange,
}: {
  label: string;
  testId: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const [hours, setHours] = useState(value.slice(0, 2));
  const [minutes, setMinutes] = useState(value.slice(3, 5));
  const minutesRef = useRef<HTMLInputElement>(null);
  const report = (h: string, m: string) =>
    onChange(h.length === 2 && m.length === 2 ? `${h}:${m}` : "");
  const digits = (raw: string, max: number, previous: string) => {
    const next = raw.replace(/\D/g, "").slice(0, 2);
    return next.length === 2 && Number(next) > max ? previous : next;
  };

  return (
    <label>
      <span>{label}</span>
      <span className="edit-input calendar-time">
        <input
          inputMode="numeric"
          placeholder="HH"
          aria-label={`${label}: hour (00 to 23)`}
          data-testid={`${testId}-hour`}
          value={hours}
          onChange={(e) => {
            const h = digits(e.target.value, 23, hours);
            setHours(h);
            report(h, minutes);
            if (h.length === 2 && h !== hours) minutesRef.current?.focus();
          }}
          onBlur={(e) => {
            // Read the box, not the state: focus moves on before the state has caught up
            const typed = e.currentTarget.value;
            const h = typed.length === 1 ? `0${typed}` : typed;
            setHours(h);
            report(h, minutes);
          }}
        />
        <span aria-hidden="true">:</span>
        <input
          ref={minutesRef}
          inputMode="numeric"
          placeholder="MM"
          aria-label={`${label}: minute (00 to 59)`}
          data-testid={`${testId}-minute`}
          value={minutes}
          onChange={(e) => {
            const m = digits(e.target.value, 59, minutes);
            setMinutes(m);
            report(hours, m);
          }}
          onBlur={(e) => {
            const typed = e.currentTarget.value;
            const m = typed.length === 1 ? `0${typed}` : typed;
            setMinutes(m);
            report(hours, m);
          }}
        />
      </span>
    </label>
  );
}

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
  // The date input is not controlled: React resetting a half-typed date to "" would wipe it
  const [date, setDate] = useState(initial?.date ?? today());
  const [start, setStart] = useState(initial?.start ?? "");
  const [end, setEnd] = useState(initial?.end ?? "");
  const [days, setDays] = useState<string[]>(initial?.days ?? []);
  const [location, setLocation] = useState(initial?.location ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  // A date already saved stays allowed even once it is past; a new one starts from today
  const earliest = initial && initial.date < today() ? initial.date : today();
  const farthest = latest();
  const dateOk = date >= earliest && date <= farthest;
  const valid = dateOk && start !== "" && end !== "" && end > start;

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
            onClick={() => onSave({ date, start, end, days, location, description })}
          >
            {saveLabel}
          </button>
        </>
      }
    >
      <div className="calendar-props">
        <label>
          <span>Date</span>
          <input
            type="date"
            className="edit-input"
            data-testid="calendar-date"
            min={earliest}
            max={farthest}
            defaultValue={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </label>
        {date !== "" && !dateOk && (
          <p className="dialog-error">
            Pick a date from {earliest} to {farthest}.
          </p>
        )}
        <div className="calendar-props-row">
          <TimeField label="Starts" testId="calendar-start" value={start} onChange={setStart} />
          <TimeField label="Ends" testId="calendar-end" value={end} onChange={setEnd} />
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
          Time, location and description are applied to upcoming events Claude created for it. The
          date and days are what Claude uses when you ask it to schedule. If you change an event in
          your calendar, the change shows here after the next sync.
        </p>
      </div>
    </Dialog>
  );
}
