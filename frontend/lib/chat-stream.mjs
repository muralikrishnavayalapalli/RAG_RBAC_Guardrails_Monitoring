/** Reads the events of one answer. `onEvent` gets every event, in order. */
export async function readEvents(body, onEvent) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() || "";
    for (const frame of frames) {
      const data = frame.split("\n").filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart()).join("\n");
      try {
        if (data) onEvent(JSON.parse(data));
      } catch (error) {
        if (!(error instanceof SyntaxError)) throw error; // one broken event does not stop the answer
      }
    }
  }
}
