import { apiRequest } from "../api/client";

export interface QueuedOutage {
  consumer_unit_id: number;
  severity_note: string;
  client_event_id: string;
  queued_at: string;
}

const QUEUE_KEY = "cerpa_offline_outage_queue_v1";

function readQueue(): QueuedOutage[] {
  try {
    const raw = localStorage.getItem(QUEUE_KEY);
    return raw ? (JSON.parse(raw) as QueuedOutage[]) : [];
  } catch {
    return [];
  }
}

function writeQueue(items: QueuedOutage[]): void {
  localStorage.setItem(QUEUE_KEY, JSON.stringify(items));
}

export function generateClientEventId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `evt-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

export function getPendingOutageCount(): number {
  return readQueue().length;
}

export function enqueueOutage(item: Omit<QueuedOutage, "queued_at">): QueuedOutage {
  const existing = readQueue();
  if (existing.some((q) => q.consumer_unit_id === item.consumer_unit_id)) {
    return existing.find((q) => q.consumer_unit_id === item.consumer_unit_id)!;
  }
  const entry: QueuedOutage = { ...item, queued_at: new Date().toISOString() };
  writeQueue([...existing, entry]);
  return entry;
}

export async function flushOutageQueue(): Promise<{ sent: number; remaining: number }> {
  const queue = readQueue();
  if (queue.length === 0 || (typeof navigator !== "undefined" && !navigator.onLine)) {
    return { sent: 0, remaining: queue.length };
  }

  const remaining: QueuedOutage[] = [];
  let sent = 0;
  for (const item of queue) {
    try {
      await apiRequest("/outages", {
        method: "POST",
        body: JSON.stringify({
          consumer_unit_id: item.consumer_unit_id,
          severity_note: item.severity_note,
          client_event_id: item.client_event_id
        })
      });
      sent += 1;
    } catch {
      remaining.push(item);
    }
  }
  writeQueue(remaining);
  return { sent, remaining: remaining.length };
}
