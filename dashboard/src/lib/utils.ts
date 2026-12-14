import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatMs(value: number): string {
  if (!Number.isFinite(value)) return "—";
  return value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${value.toFixed(0)} ms`;
}

export function formatPercent(value: number, digits = 2): string {
  if (!Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatNumber(value: number): string {
  if (!Number.isFinite(value)) return "—";
  return value.toLocaleString("en-US");
}

export function formatClock(tsMs: number): string {
  return new Date(tsMs).toLocaleTimeString("en-GB", { hour12: false });
}

export function formatDateTime(tsMs: number): string {
  return new Date(tsMs).toLocaleString("en-GB", { hour12: false });
}

export function formatRelativeTime(tsMs: number, nowMs = Date.now()): string {
  const diff = Math.max(0, nowMs - tsMs);
  if (diff < 60_000) return `${Math.max(1, Math.floor(diff / 1000))}s ago`;
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)}m ago`;
  return formatClock(tsMs);
}