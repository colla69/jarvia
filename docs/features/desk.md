# The window

`jarvia run` opens a window that you look at, not read. It works with the voice on and off; see
[the voice](voice.md).

From top to bottom:

1. **The orb.** It shows what Jarvia does.
2. **The state in one word**, in the colour of the orb: `LISTENING`, `THINKING` or `SPEAKING`.
   Nothing stands there while Jarvia waits for you.
3. **Your words.** While you speak, the text heard so far. The words that two hearings in a row
   agree on are white; the words that are still a guess are grey. After you finish, the line
   shows the whole text until Jarvia answers.
4. **Jarvia's last answer**, smaller and grey. Your next line clears it.
5. **A note**, such as a problem with the voice, and the waiting lines, such as
   `Waiting for alpha, 3 min`.
6. **The input line**, and beside it the button `Whole talk`. It shows and hides the whole
   conversation. The conversation is hidden at the start.

The orb by state:

| State | Colour | Motion |
|---|---|---|
| Waiting for you, or a line you have not seen | blue-green, dim | still |
| Listening | light green | the ring grows and shrinks with the loudness of the microphone |
| Thinking | violet | a dashed ring turns slowly |
| Speaking | amber | the ring pulses evenly, about twice a second |
| Failed | red | still |

The orb paints itself only while the window is open and the orb moves.

## Try it

1. Run `jarvia run`. The window opens with a dim orb.
2. Type a question and press Enter. The orb turns violet and says `THINKING`, and your line stays
   under it.
3. When the answer comes, the orb turns amber, your line goes away and the answer stands under
   the orb.
4. Press `Whole talk` to see the whole conversation, and press it again to hide it.
5. With the voice on, speak. The orb turns light green and its ring follows your voice. Your words
   appear while you speak, the new ones grey.

## What it cannot do

- It shows no sessions and no list of what happened. These come later.
- It has no muted state, because Jarvia cannot be muted yet.
- The loudness comes from the microphone frames as they are read. While the hearing model works on
  a long utterance, the ring can stand still for a moment and then catch up.
