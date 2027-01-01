/**
 * Keeps the chats of one user when the page is refreshed.
 * sessionStorage belongs to one browser tab and is empty after the tab is closed.
 */
const PREFIX = "chats:";
const MAX_MESSAGES = 30;
const MAX_CHATS = 12;

export const newChat = () => ({ id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, messages: [] });

export const titleOf = (chat) => chat.messages[0]?.question || "New chat";

export function loadChats(username, storage) {
  try {
    const chats = JSON.parse(storage.getItem(PREFIX + username) || "[]");
    if (!Array.isArray(chats)) return [];
    return chats.filter((chat) => chat?.id && Array.isArray(chat.messages)).map((chat) => ({
      ...chat,
      // A question that was still running has no answer anymore.
      messages: chat.messages.map((message) => message.status === "pending" ? { ...message, status: "stopped", answer: "" } : message),
    }));
  } catch {
    return [];
  }
}

/** The newest chat is first. If the storage is full, the oldest chats go. */
export function saveChats(username, chats, storage) {
  let keep = chats.filter((chat) => chat.messages.length).slice(0, MAX_CHATS)
    .map((chat) => ({ ...chat, messages: chat.messages.slice(-MAX_MESSAGES) }));
  while (true) {
    try {
      storage.setItem(PREFIX + username, JSON.stringify(keep));
      return;
    } catch {
      if (!keep.length) return; // the chat still works without saving
      keep = keep.slice(0, -1);
    }
  }
}

/** The last finished questions of the user, so that the API understands "And in Sales?". */
export function earlierQuestions(messages) {
  return messages.filter((message) => message.status === "complete" && !message.refused)
    .slice(-3).map((message) => (message.understood || message.question).slice(0, 1000));
}

/** Another person signs in after an expired session: only their own chats may stay. */
export function keepOnlyChats(username, storage) {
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
