# SDK design in plain words

Written 2026-12-31. A short, non-technical summary of
[sdk-design-building-blocks.md](sdk-design-building-blocks.md). Read this first, then the full
file for details. Section numbers match the full file.

Think of the SDK as a **flight recorder** in the app: it quietly writes down what happens and
sends the notes home later. Each part answers one question about that recorder.

---

**0. How to think about it**
First imagine the code the app developer wants to write. Then follow one note from the moment
it's written until it arrives at Tracewise.

**1. Marking a step**
There are three ways to tell the SDK "a step starts here and ends here":
- Press start and stop by hand. If the app crashes in between, stop is never pressed.
- Wrap the step in a block. The block always closes, even after a crash.
- Put a label on a whole function. It takes the least effort, but only fits when the step is
  exactly one function.

If the app hits an error, the recorder writes it down and lets the app see it as usual. It must
never hide it.

**2. Knowing which step is inside which**
Either the developer says "this step belongs to that one" every time, or the SDK remembers which
step is open right now. The second is easier for the developer. Each user request gets its own
memory, so two users chatting at once don't get mixed up.

**3. Traces vs steps**
A trace is the whole request and a span is one step inside it. Tracewise only accepts either one
once it has finished. You decide how a trace begins and ends.

**4. Filling in details**
The SDK gives each step an ID and a start and end time (always in one fixed timezone, UTC). The
developer adds input and output. If something can't be saved as text, convert it or leave it
out, but never crash.

**5. The waiting area (buffer)**
Finished notes wait in a box. A helper sends them every few seconds, or when enough have piled
up. If the box is full because Tracewise has been down a long time, throw some notes away. Never
make the app wait.

**6. The helper (background thread)**
A second worker inside the app sends the notes, so the app never waits. When the app shuts down,
send what's left first (that's "flush"), but give up after a short time.

**7. Sending**
Never wait forever for an answer. If the problem is temporary (server busy or down), try again
after waiting longer each time, a few times at most. If the request itself is wrong (bad key,
bad data), don't retry. Log it and drop it.

**8. Mistakes inside the recorder**
The recorder catches its own errors and writes them to a log, so they never reach the app. The
helper also catches its own errors, or it would stop sending without anyone noticing.

**9. Settings**
The server address, the key, how often to send, and an on/off switch. The developer passes them
in code or sets them outside the code.

**10. Other tools**
OpenTelemetry and Langfuse (similar tracing tools) made the same choices: an easy way to mark
steps, automatic nesting, a box with a size limit, sending from a background worker, and
dropping notes rather than hurting the app.

---

**One line:** write notes quietly, send them in the background, and if anything goes wrong,
lose a few notes rather than slow down or break the app.
