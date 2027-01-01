import assert from "node:assert/strict";
import { test } from "node:test";
import { clearChats, keepOnlyChat, loadChat, saveChat } from "../lib/chat-history.mjs";

function fakeStorage() {
  const data = new Map();
  return { getItem: (key) => data.get(key) ?? null, setItem: (key, value) => data.set(key, value), clear: () => data.clear() };
}

test("the chat is still there after a refresh, but only for the same user", () => {
  const storage = fakeStorage();
  const messages = [{ id: 1, question: "Hi", answer: "Hello", status: "complete" }];
  saveChat("bob", messages, storage);
  assert.deepEqual(loadChat("bob", storage), messages);
  assert.deepEqual(loadChat("alice", storage), []);
});

test("an unfinished question is marked as stopped", () => {
  const storage = fakeStorage();
  saveChat("bob", [{ id: 1, question: "Hi", answer: "", status: "pending" }], storage);
  assert.equal(loadChat("bob", storage)[0].status, "stopped");
});

test("only the last 30 messages are kept, and signing out removes all", () => {
  const storage = fakeStorage();
  saveChat("bob", Array.from({ length: 40 }, (_, id) => ({ id, status: "complete" })), storage);
  assert.equal(loadChat("bob", storage).length, 30);
  assert.equal(loadChat("bob", storage)[0].id, 10);
  clearChats(storage);
  assert.deepEqual(loadChat("bob", storage), []);
});

test("another user removes the chat of the previous one", () => {
  const storage = fakeStorage();
  saveChat("bob", [{ id: 1, status: "complete" }], storage);
  keepOnlyChat("bob", storage);
  assert.equal(loadChat("bob", storage).length, 1);
  keepOnlyChat("alice", storage);
  assert.deepEqual(loadChat("bob", storage), []);
});

test("broken or blocked storage does not break the page", () => {
  assert.deepEqual(loadChat("bob", { getItem: () => "{broken" }), []);
  const blocked = { getItem() { throw new Error(); }, setItem() { throw new Error(); }, clear() { throw new Error(); } };
  assert.deepEqual(loadChat("bob", blocked), []);
  saveChat("bob", [], blocked);
  clearChats(blocked);
});
