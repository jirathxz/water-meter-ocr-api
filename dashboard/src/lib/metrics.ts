/**
 * Rules for how a change against the previous window is described.
 *
 * The point is to never print a number that cannot be trusted. A percentage off a
 * one-request baseline is noise, and dividing by a zero baseline is meaningless, so
 * this picks the unit that actually carries information for each case instead of
 * always reaching for "%".
 */

export type DeltaKind = "none" | "flat" | "new" | "absolute" | "percent";

export type Delta = {
  kind: DeltaKind;
  direction: "up" | "down" | "flat";
  label: string;
  /** Raw previous value, for the tooltip, so the claim can be checked. */
  previousLabel: string;
};

const COUNT_BASELINE_FLOOR = 10;
const PERCENT_CAP = 999;

export function describeDelta(
  current: number,
  previous: number | undefined | null,
  options: { isRatio?: boolean } = {},
): Delta {
  const { isRatio = false } = options;

  if (
    previous === undefined ||
    previous === null ||
    !Number.isFinite(previous) ||
    !Number.isFinite(current)
  ) {
    return { kind: "none", direction: "flat", label: "ไม่มีฐานข้อมูล", previousLabel: "—" };
  }

  const previousLabel = isRatio
    ? `${(previous * 100).toFixed(2)}%`
    : previous.toLocaleString("en-US");

  if (current === previous) {
    return { kind: "flat", direction: "flat", label: "คงที่", previousLabel };
  }

  const direction = current > previous ? "up" : "down";

  if (previous === 0) {
    if (isRatio) {
      // Off a zero baseline, percentage points are the honest unit.
      const points = (current - previous) * 100;
      return {
        kind: "absolute",
        direction,
        label: `${points > 0 ? "+" : "−"}${Math.abs(points).toFixed(2)} pp`,
        previousLabel,
      };
    }
    return { kind: "new", direction, label: `+${current.toLocaleString("en-US")} ใหม่`, previousLabel };
  }

  if (!isRatio && previous < COUNT_BASELINE_FLOOR) {
    // A percentage off a handful of requests says more about the baseline than the
    // trend, so report the absolute move.
    const difference = current - previous;
    return {
      kind: "absolute",
      direction,
      label: `${difference > 0 ? "+" : "−"}${Math.abs(difference).toLocaleString("en-US")}`,
      previousLabel,
    };
  }

  const change = ((current - previous) / previous) * 100;
  if (Math.abs(change) > PERCENT_CAP) {
    return {
      kind: "percent",
      direction,
      label: `${change > 0 ? ">" : "<"}${change > 0 ? PERCENT_CAP : -PERCENT_CAP}%`,
      previousLabel,
    };
  }
  return {
    kind: "percent",
    direction,
    label: `${change > 0 ? "+" : "−"}${Math.abs(change).toFixed(1)}%`,
    previousLabel,
  };
}

/**
 * Colour is reserved for things that need attention, so a healthy move stays
 * neutral and only a bad one turns amber. `invert` marks metrics where a rise is
 * bad: error rate, latency and rejection rate.
 */
export function deltaTone(delta: Delta, invert: boolean): "warn" | "muted" {
  if (delta.kind === "none" || delta.direction === "flat") return "muted";
  const rising = delta.direction === "up";
  const isBad = invert ? rising : !rising;
  return isBad ? "warn" : "muted";
}

/** Compact axis ticks: 1000 -> 1k, so the label fits the axis gutter. */
export function formatAxisTick(value: number): string {
  if (!Number.isFinite(value)) return "";
  if (Math.abs(value) >= 1000) {
    const thousands = value / 1000;
    return `${thousands % 1 === 0 ? thousands : thousands.toFixed(1)}k`;
  }
  return String(value);
}

/** Short relative time for lists: "just now", "4m ago", "3h ago", then a date. */
export function formatRelative(tsMs: number, nowMs: number = Date.now()): string {
  const seconds = Math.max(0, Math.round((nowMs - tsMs) / 1000));
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return new Date(tsMs).toLocaleDateString("en-GB", { day: "2-digit", month: "short" });
}