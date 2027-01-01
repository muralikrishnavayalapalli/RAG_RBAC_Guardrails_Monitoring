/**
 * Keeps the chat of one user when the page is refreshed.
 * sessionStorage belongs to one browser tab and is empty after the tab is closed.
 */
const PREFIX = "chat:";
const MAX_MESSAGES = 30;

export function loadChat(username, storage) {
  try {
    const messages = JSON.parse(storage.getItem(PREFIX + username) || "[]");
    if (!Array.isArray(messages)) return [];
    // A question that was still running has no answer anymore.
    return messages.map((message) => message.status === "pending"
      ? { ...message, status: "stopped", answer: "Response stopped." }
      : message);
  } catch {
    return [];
  }
}

export function saveChat(username, messages, storage) {
  try {
    storage.setItem(PREFIX + username, JSON.stringify(messages.slice(-MAX_MESSAGES)));
  } catch {
    // The chat still works without saving, for example if the storage is full.
  }
}

/** Another person signs in after an expired session: only their own chat may stay. */
export function keepOnlyChat(username, storage) {
  try {
    const own = storage.getItem(PREFIX + username);
    storage.clear();
    if (own) storage.setItem(PREFIX + username, own);
  } catch {}
}

/** After signing out, the next person on this computer must not see anything. */
export function clearChats(storage) {
  try {
    storage.clear();
  } catch {}
}
