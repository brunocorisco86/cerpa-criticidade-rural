import { apiRequest } from "../api/client";

export type OfflineItemState = "PENDING" | "SENDING" | "FAILED";

export interface QueuedOutage {
  consumer_unit_id: number;
  property_name?: string;
  severity_note: string;
  client_event_id: string;
  queued_at: string;
  state: OfflineItemState;
  last_error?: string | null;
}

const QUEUE_KEY = "cerpa_offline_outage_queue_v1";

export function readOutageQueue(): QueuedOutage[] {
  try {
    const raw = localStorage.getItem(QUEUE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as QueuedOutage[];
    return parsed.map((item) => ({ ...item, state: item.state || "PENDING" }));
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
  return readOutageQueue().length;
}

export function enqueueOutage(
  item: Omit<QueuedOutage, "queued_at" | "state" | "last_error">
): QueuedOutage {
  const existing = readOutageQueue();
  const match = existing.find((q) => q.consumer_unit_id === item.consumer_unit_id);
  if (match) return match;
  const entry: QueuedOutage = {
    ...item,
    queued_at: new Date().toISOString(),
    state: "PENDING",
    last_error: null
  };
  writeQueue([...existing, entry]);
  return entry;
}

export function removeQueuedOutage(clientEventId: string): QueuedOutage[] {
  const updated = readOutageQueue().filter((item) => item.client_event_id !== clientEventId);
  writeQueue(updated);
  return updated;
}

export async function flushOutageQueue(): Promise<{ sent: number; remaining: number }> {
  const queue = readOutageQueue();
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
    } catch (err) {
      remaining.push({
        ...item,
        state: "FAILED",
        last_error: err instanceof Error ? err.message : "Falha de conexão"
      });
    }
  }
  writeQueue(remaining);
  return { sent, remaining: remaining.length };
}
