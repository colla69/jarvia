# Jarvia: project brief

> **Superseded on 30 December 2026.** The design changed after this brief: no phone, one Jarvia per
> machine, speech handled locally. See [architecture.md](architecture.md). The brief stays as the
> record of where the project started, and section 6 still holds.

"Just a rather very intelligent asshole." Written on 28 December 2026 from a voice conversation, and checked against docs and source code that day.

**For Claude Code:** read all of this first. Then start milestone 0, one step at a time, and stop at the decision at the end of it. Don't write Jarvia code before that decision. The owner has been a developer for about 15 years, so skip the basics.

## 1. The goal

One voice on the phone, in front of all the owner's Claude Code sessions.

The owner talks. Jarvia works out which project is meant, passes the request on, and says what came back. It should feel like talking to the Claude app's voice mode, because that already feels right.

Jarvia must:

- work across many projects and repositories
- run several sessions at once and switch between them by voice
- talk about anything, with or without a project
- run on the owner's own computer, where the code, tools and tests are
- **speak up** when a job finishes or needs an answer

It will be public on GitHub and should be good enough to make people want to work with the owner. Making money from it is not a goal.

## 2. Decided

- **Name:** Jarvia.
- **Licence:** GPL is fine. That allows building on claude-voice.
- **Cost:** no paid hosting. The Mac runs it, so the Mac has to be on, awake and online.
- **Not GitHub Pages:** it only serves static files. It's fine later for a project page or a demo with made-up data.
- **Order:** get it working first. Heavy security work comes before going public, not before the first test.

**Two rules from day one:**

1. No keys, passwords or tokens in the repository, ever. Git history keeps them.
2. Nothing stays reachable from the internet. The one exception is the phone test in milestone 0, which has its own limits.

## 3. What already exists

The idea isn't new, and more than a dozen projects try it. These are the useful ones. Their docs and parts of their code were read. **None of them has been run.**

| Project | What it does well | What's missing for us | Licence |
|---|---|---|---|
| [claude-voice](https://github.com/roykollensvendsen/claude-voice) | Uses the Claude app's own voice mode to reach the Claude Code sessions on your computer, across projects | It can't speak first. Little sign of Mac testing. | GPL-3.0-or-later: can be built on |
| [voice-orchestrator](https://github.com/SASanchezz/voice-orchestrator) | One handler in front of many project sessions, with careful routing and safety rules | No phone. Made for sitting at the Mac. | None: read, don't copy |
| [jhonyralph/jarvis](https://github.com/jhonyralph/jarvis) | Phone web app, Tailscale, several machines | Live conversation uses OpenAI's voice | None: read, don't copy |
| [Voice Bridge](https://github.com/ChrisDNavarro/voice-bridge) | Small and clear, with well-documented experiments | Android only, still early | MIT: can be reused with its notice |
| [CVA](https://github.com/dakshgarg114/claude-code-voice-agent) | Free local speech recognition and voice on the Mac, phone page over Tailscale | Can't open sessions it didn't start | MIT: can be reused with its notice |

Anthropic's own Claude Duet is close too, but it isn't available in the EEA, the UK or Switzerland yet.

**Where Jarvia can stand out:** speaking up by itself, really knowing the owner's projects, and approvals that provably come from the owner.

## 4. Milestone 0: try claude-voice before writing code

How it works: the Claude app talks to a small program on the Mac, called the bridge. The bridge starts sessions, sends them messages and reads back their answers.

```
Claude app, voice mode  -->  public address + login  -->  bridge on the Mac  -->  Claude Code sessions
```

**What to expect on a Mac:** the README says macOS works, but the project's automated tests run on Linux and Windows only. Some features read Linux system files that a Mac doesn't have. Running it as a background service is Linux only. Write down everything that breaks.

### Step A: on the Mac only, nothing public

Make a folder with **two unimportant test projects**. Not real client or work code.

```bash
mkdir -p ~/jarvia-test            # put the two test projects in here
curl -LsSf https://astral.sh/uv/install.sh | sh     # only if uv is missing
export PATH="$HOME/.local/bin:$PATH"
uv tool install git+https://github.com/roykollensvendsen/claude-voice@bff16de6877f1765b775a09f9a1d7ebcf58935bf
CLAUDE_VOICE_ROOT=~/jarvia-test claude-voice check
claude mcp add --env CLAUDE_VOICE_ROOT=$HOME/jarvia-test --scope user claude-voice -- claude-voice serve
```

The long code pins the exact version that was read for this brief. Keep `--env` before `--scope`: Claude Code [rejects the command](https://code.claude.com/docs/en/mcp) if the name comes straight after `--env`.

Then open `claude` and test by typing:

1. "Which Claude Code sessions are running on this computer?"
2. Start a session in each test project and give both a small task.
3. Ask what's new, without naming a project.
4. Ask for something that needs approval. Say no once and yes once.
5. Check whether it sees sessions from the Claude **desktop app**, such as New Branch. This is unknown.

If this doesn't work, stop and report. Don't go on to step B.

### Step B: from the phone, for the length of the test

The Claude app reaches the bridge over the internet, so it needs a public address for this step. **Ask the owner before opening it.** Limits:

- only the two test projects are in the allowed folder
- it's protected by a login secret, which is never printed or committed
- it's switched off as soon as the test ends

It needs a free [Tailscale](https://tailscale.com/pricing) account with Funnel turned on. Follow "Run it as a service and reach it from the phone" in the claude-voice README. On a Mac, run the bridge in a terminal instead of installing the service:

```bash
export CLAUDE_VOICE_ROOT=~/jarvia-test
export CLAUDE_VOICE_TOKEN=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
export CLAUDE_VOICE_PUBLIC_HOSTS=<machine>.<tailnet>.ts.net
claude-voice serve --transport http

# in a second terminal
tailscale funnel --bg --https=443 http://127.0.0.1:8811
# after the test
tailscale funnel --https=443 off
```

Add `https://<machine>.<tailnet>.ts.net/mcp` as a custom connector in the Claude app, then start a voice call.

### Step C: judge it

Have one real 10-minute conversation, then write the answers in `docs/trial.md`:

- Does it feel as natural as a normal voice call? How long are the silences?
- Did every request reach the right project?
- What happens when a job finishes while you're talking about something else?
- Did approving by voice work, and did it feel safe?
- What didn't work on the Mac?

### The decision

| Choose | If |
|---|---|
| **Path 1: build on claude-voice** | The voice feels right and the Mac problems are fixable. Jarvia becomes the brain on top. |
| **Path 2: build our own** | The voice is too slow, the Mac support is too weak, or a public address isn't acceptable. |

Under path 1, also compare a **fork** with a **separate program that uses claude-voice's plugins and event feed**. The code is about 37,000 lines and includes a lot that Jarvia doesn't need, so a full fork means looking after all of it.

## 5. After the decision

### Path 1: the brain on top

- **1. Know the projects.** A list of projects with spoken nicknames, current focus, standing rules, and a short memory of what each session did last. *Done when* 20 realistic sentences, written beforehand, all go to the right place or get one short question.
- **2. Speak up.** During a call, Jarvia reports finished work at the next pause. Outside a call, the phone gets a notification. The Claude app can't be made to talk first, because the bridge can only answer when it's asked. So test this limit early. *Done when* a job that finishes mid-conversation is reported without being asked for.
- **3. Prove it's the owner.** The bridge can't tell a "yes" the owner spoke from one the assistant made up. Risky actions therefore need a tap on the phone. *Done when* a made-up approval is refused in a test.

### Path 2: our own

```
Phone web app  -->  private connection (Tailscale) + login  -->  backend on the Mac  -->  handler  -->  sessions
```

- The backend does login, speech, approvals and the log. Suggested language: Python with the [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview).
- The handler is a Claude session that only routes and talks. It has no shell and no file access.
- Each worker is one Claude Code session in its own project folder.
- Approvals go straight between the worker and the phone, never through the handler.
- Use local speech recognition first, because it's free.
- Build in this order: two sessions from a terminal, the handler by text, the phone with push-to-talk, then hands-free.

## 6. What others learned the hard way

**Sessions**

- **Never open the same session in two places.** Voice Bridge tested it: one side's messages vanished from the history. [Anthropic's docs](https://code.claude.com/docs/en/sessions) warn about it too. Work on a copy (a fork) instead.
- Long handler conversations get slow and expensive. voice-orchestrator restarts its handler every hour with a summary of 120 words or less.
- Remove `ANTHROPIC_API_KEY` from what the sessions see. Otherwise the API is billed instead of the Claude plan. With a plan login, usage [counts against the plan's limits](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan).

**Finding the right project**

- Speech recognition mangles project names. Pass on the name as heard and match it in code: exact, then starts with, then contains. Add nicknames. If it's still unclear, ask.
- Repeat back anything that changes something before doing it. Questions and analysis can start at once.

**Approvals**

- The approval callback is skipped for anything the project's settings already allow. A `PreToolUse` hook that answers "ask" closes that gap. Voice Bridge tested both cases.
- Check for risky commands in code, against the owner's own words, not by asking the model.
- Silence means no.
- An approval nobody sees is useless. Over five days, claude-voice logged 66 requests. 59 of them ended up in the terminal while the owner was often away from the computer. Approvals have to reach the phone.

**Talking**

- Spoken answers are one to three sentences. The full text stays on screen.
- The voice picks a tool by the first line of its description, so write that line carefully.
- In claude-voice, a message to a session takes about 4 to 5 seconds, or 13 to 16 when its helper has to start first. Say something straight away instead of going silent.
- Background talk happens. A sentence that isn't meant for Jarvia must not start work.

## 7. Before the repository goes public

- The whole history is scanned for secrets, and GitHub's push protection is on.
- Someone who didn't write the code, or a fresh Claude session, has tried to break the login, approvals and routing. Serious findings are fixed.
- No real project names, transcripts, recordings, machine names or addresses are in the repository.
- GitHub never controls the Mac: no automatic deployment and no self-hosted runner.
- Out of the box it listens only on the local machine and won't start without a login.
- Tests cover login, approvals and routing.
- The README claims only what was tested, credits the projects it builds on, and keeps their licence notices.
- "Jarvia" has been checked for existing projects and trademarks.
- The rules for other people's use are checked. Anthropic [doesn't allow outside products to offer Claude login](https://code.claude.com/docs/en/agent-sdk/overview) without approval.

## 8. Questions for the owner

- iPhone or Android?
- What went wrong in the earlier attempt?
- Which languages should it understand?
- Can the Mac stay on all day?

None of these blocks step A.

## 9. How to work

- Try the simplest thing first. Go deeper only when it fails.
- Check the docs or the code before stating how something behaves. Mark anything unverified.
- Finish and show one step before starting the next.
- Keep reports short: what works, what doesn't, what needs a decision.
