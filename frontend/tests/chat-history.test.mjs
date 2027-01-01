import assert from "node:assert/strict";
import { test } from "node:test";
import { clearChats, earlierQuestions, keepOnlyChats, loadChats, saveChats, titleOf } from "../lib/chat-history.mjs";

function fakeStorage(limit = Infinity) {
  const data = new Map();
  return {
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => { if (value.length > limit) throw new Error("full"); data.set(key, value); },
    clear: () => data.clear(),
  };
}
const chat = (id, ...messages) => ({ id, messages });
const done = (id) => ({ id, question: `Question ${id}`, answer: "Hello", status: "complete" });

test("the chats are still there after a refresh, but only for the same user", () => {
  const storage = fakeStorage();
  const chats = [chat("b", done(2)), chat("a", done(1))];
  saveChats("bob", chats, storage);
  assert.deepEqual(loadChats("bob", storage), chats);
  assert.equal(titleOf(chats[0]), "Question 2");
  assert.deepEqual(loadChats("alice", storage), []);
});

test("an unfinished question is marked as stopped, and empty chats are not saved", () => {
  const storage = fakeStorage();
  saveChats("bob", [chat("new"), chat("a", { ...done(1), status: "pending" })], storage);
  assert.equal(loadChats("bob", storage).length, 1);
  assert.equal(loadChats("bob", storage)[0].messages[0].status, "stopped");
});

test("only the newest chats and messages are kept", () => {
  const storage = fakeStorage();
  saveChats("bob", Array.from({ length: 20 }, (_, id) => chat(`c${id}`, ...Array.from({ length: 40 }, (_, number) => done(number)))), storage);
  const chats = loadChats("bob", storage);
  assert.equal(chats.length, 12);
  assert.equal(chats[0].messages.length, 30);
  assert.equal(chats[0].messages[0].id, 10);
});

test("a full storage loses only the oldest chats", () => {
  const storage = fakeStorage(200);
  saveChats("bob", [chat("new", done(3)), chat("old", done(2)), chat("older", done(1))], storage);
  assert.deepEqual(loadChats("bob", storage).map((item) => item.id), ["new", "old"]);
});

test("the API gets the last three finished questions, never answers", () => {
  const messages = [done(1), done(2), { ...done(3), understood: "Complete question 3" }, { ...done(4), refused: true }, { ...done(5), status: "error" }, done(6)];
  assert.deepEqual(earlierQuestions(messages), ["Question 2", "Complete question 3", "Question 6"]);
});

test("another user and signing out remove the chats", () => {
  const storage = fakeStorage();
  saveChats("bob", [chat("a", done(1))], storage);
  keepOnlyChats("bob", storage);
  assert.equal(loadChats("bob", storage).length, 1);
  keepOnlyChats("alice", storage);
  assert.deepEqual(loadChats("bob", storage), []);
  saveChats("bob", [chat("a", done(1))], storage);
  clearChats(storage);
  assert.deepEqual(loadChats("bob", storage), []);
});

test("broken or blocked storage does not break the page", () => {
  assert.deepEqual(loadChats("bob", { getItem: () => "{broken" }), []);
  const blocked = { getItem() { throw new Error(); }, setItem() { throw new Error(); }, clear() { throw new Error(); } };
  assert.deepEqual(loadChats("bob", blocked), []);
  saveChats("bob", [chat("a", done(1))], blocked);
  clearChats(blocked);
});
