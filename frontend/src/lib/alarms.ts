import { api } from "./api";

export type AlarmReason = "no_answer" | "help" | "test";
export type OpenAlarm = {
  id: string;
  name: string;
  person: string;
  reason: AlarmReason;
  happened_at: string;
};
export const TRY_AGAIN = 3000; // milliseconds

/** A random number as UUID. crypto.randomUUID only exists on HTTPS pages. */
function newId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})/, "$1-$2-$3-$4-");
}

/**
 * Tries until the server has confirmed the alarm. The id is always the same, so an alarm
 * that arrives twice still exists only once. Returns a function that ends it.
 */
export function sendAlarm(
  alarm: { reason: AlarmReason; time: Date },
  onSent: (told: string[]) => void,
) {
  const id = newId();
  let isOver = false;
  let timer: ReturnType<typeof setTimeout>;
  async function send() {
    try {
      const { told } = await api.put<{ told: string[] }>(`/alarms/${id}`, {
        reason: alarm.reason,
        happened_at: alarm.time.toISOString(),
      });
      if (!isOver) onSent(told);
    } catch {
      if (!isOver) timer = setTimeout(send, TRY_AGAIN);
    }
  }
  void send();
  return () => {
    isOver = true;
    clearTimeout(timer);
  };
}
