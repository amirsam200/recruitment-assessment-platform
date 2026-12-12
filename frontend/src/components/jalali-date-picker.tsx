"use client";

import { useMemo, useState } from "react";

type JalaliDatePickerProps = {
  id: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  placeholder?: string;
  "aria-label"?: string;
};

const persianPartsFormatter = new Intl.DateTimeFormat("en-u-ca-persian", {
  year: "numeric",
  month: "numeric",
  day: "numeric",
});
const persianMonthFormatter = new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
  month: "long",
  year: "numeric",
});
const persianDateFormatter = new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
  day: "numeric",
  month: "long",
  year: "numeric",
});
const persianNumberFormatter = new Intl.NumberFormat("fa-IR");
const weekdayFormatter = new Intl.DateTimeFormat("fa-IR", { weekday: "short" });

function dateParts(date: Date) {
  const parts = persianPartsFormatter.formatToParts(date);
  return {
    year: Number(parts.find((part) => part.type === "year")?.value),
    month: Number(parts.find((part) => part.type === "month")?.value),
    day: Number(parts.find((part) => part.type === "day")?.value),
  };
}

function localDate(value: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return null;
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]), 12);
  return Number.isNaN(date.getTime()) ? null : date;
}

function toDateValue(date: Date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function firstDayOfPersianMonth(date: Date) {
  const first = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 12);
  const target = dateParts(first);
  for (let offset = 0; offset < 32; offset += 1) {
    const candidate = new Date(first);
    candidate.setDate(first.getDate() - offset);
    const parts = dateParts(candidate);
    if (parts.year === target.year && parts.month === target.month && parts.day === 1) {
      return candidate;
    }
  }
  return first;
}

function shiftPersianMonth(firstDay: Date, direction: -1 | 1) {
  const probe = new Date(firstDay);
  probe.setDate(probe.getDate() + (direction === -1 ? -15 : 35));
  return firstDayOfPersianMonth(probe);
}

const weekdays = Array.from({ length: 7 }, (_, index) => {
  const saturday = new Date(2024, 0, 6 + index, 12);
  return weekdayFormatter.format(saturday);
});

export function JalaliDatePicker({
  id,
  value,
  onChange,
  disabled = false,
  placeholder = "انتخاب تاریخ شمسی",
  "aria-label": ariaLabel = "انتخاب تاریخ",
}: JalaliDatePickerProps) {
  const selectedDate = localDate(value);
  const [open, setOpen] = useState(false);
  const [visibleMonth, setVisibleMonth] = useState(() =>
    firstDayOfPersianMonth(selectedDate ?? new Date()),
  );

  const cells = useMemo(() => {
    const first = firstDayOfPersianMonth(visibleMonth);
    const offset = (first.getDay() + 1) % 7;
    const start = new Date(first);
    start.setDate(first.getDate() - offset);
    return Array.from({ length: 42 }, (_, index) => {
      const date = new Date(start);
      date.setDate(start.getDate() + index);
      const parts = dateParts(date);
      const firstParts = dateParts(first);
      return {
        date,
        day: parts.day,
        inMonth: parts.year === firstParts.year && parts.month === firstParts.month,
        value: toDateValue(date),
      };
    });
  }, [visibleMonth]);

  const selectedLabel = selectedDate
    ? persianDateFormatter.format(selectedDate)
    : "";
  const monthLabel = persianMonthFormatter.format(visibleMonth);

  function openPicker() {
    if (disabled) return;
    setVisibleMonth(firstDayOfPersianMonth(selectedDate ?? new Date()));
    setOpen((current) => !current);
  }

  return (
    <div className="jalali-picker" dir="rtl">
      <button
        id={id}
        type="button"
        className="jalali-picker-trigger"
        onClick={openPicker}
        disabled={disabled}
        aria-label={ariaLabel}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={`${id}-calendar`}
      >
        <span className={selectedDate ? "jalali-picker-value" : "jalali-picker-placeholder"}>
          {selectedLabel || placeholder}
        </span>
        <span className="jalali-picker-trigger-icon" aria-hidden="true">▦</span>
      </button>

      {open && (
        <div className="jalali-calendar" id={`${id}-calendar`} role="dialog" aria-label="تقویم شمسی">
          <div className="jalali-calendar-header">
            <button type="button" className="jalali-calendar-nav" onClick={() => setVisibleMonth((month) => shiftPersianMonth(month, -1))} aria-label="ماه قبل">‹</button>
            <strong>{monthLabel}</strong>
            <button type="button" className="jalali-calendar-nav" onClick={() => setVisibleMonth((month) => shiftPersianMonth(month, 1))} aria-label="ماه بعد">›</button>
          </div>
          <div className="jalali-calendar-grid jalali-calendar-weekdays">
            {weekdays.map((day, index) => <span key={index}>{day}</span>)}
          </div>
          <div className="jalali-calendar-grid jalali-calendar-days">
            {cells.map((cell) => {
              const isSelected = cell.value === value;
              const isToday = cell.value === toDateValue(new Date());
              return (
                <button
                  key={cell.value}
                  type="button"
                  className={[
                    "jalali-calendar-day",
                    cell.inMonth ? "" : "outside",
                    isSelected ? "selected" : "",
                    isToday ? "today" : "",
                  ].filter(Boolean).join(" ")}
                  onClick={() => {
                    onChange(cell.value);
                    setOpen(false);
                  }}
                  aria-pressed={isSelected}
                  aria-label={persianDateFormatter.format(cell.date)}
                  tabIndex={cell.inMonth ? 0 : -1}
                >
                  {persianNumberFormatter.format(cell.day)}
                </button>
              );
            })}
          </div>
          <div className="jalali-calendar-footer">
            <button type="button" onClick={() => {
              const today = new Date();
              onChange(toDateValue(today));
              setVisibleMonth(firstDayOfPersianMonth(today));
              setOpen(false);
            }}>امروز</button>
            <button type="button" onClick={() => setOpen(false)}>بستن</button>
          </div>
        </div>
      )}
    </div>
  );
}
