# Clewbert

Boards you can talk to, with a team of AI agents that works on them.

![The Start here board: a PDF, a Markdown file, a picture, YouTube and GitHub cards, and sticky notes on one canvas](docs/start-here.png)

A clew is the ball of thread that led Theseus out of the labyrinth; it is where the word "clue" comes from.
You bring the pile of screenshots, links, PDFs and half-formed ideas. Clewbert and its helpers find the thread.

Paste screenshots, links, PDFs and any file onto an endless canvas, add sticky notes and frames, and pan and zoom
like Miro. Then ask the board questions out loud or by typing, or hand a task to a team of agents: the task becomes a
frame on the board, and the agents fill it with notes, links, working demos and questions for you.

## What it does

- **Canvas:** sticky notes, text, arrows, frames, drawing, emoji, images, videos, PDFs and any dropped file. Copy and paste (also between boards), Option-drag to copy. Boards live in spaces.
- **Talk to your boards:** questions are answered only from what is on the board, with the items it used highlighted. Works from one board, one space, or all boards.
- **Agent teams:** each board has a team: a Lead and teammates with roles in plain words, in an org chart you can rearrange. A task goes to the Lead, who hands parts to teammates (each part is its own frame, joined by an arrow) and writes the final answer. Agents can search the web, read pages and code, use a real browser, and build demos you can open. They ask before anything that sends, buys, books, posts or signs up. The **Teams** switch in Settings is on to start with; switched off, one agent does the whole job, which is faster but less reliable on big jobs (on 15 real jobs the team passed all 15 and one agent passed 12).
- **Hand a card to a teammate:** select a card and press the people button to pick a teammate. It rewrites that one card and touches nothing else on the board.
- **Questions as cards:** when an agent needs you, its question shows up as a card on the board, with choices to tap. Every question waiting for you across all boards is listed on the Agents screen under **Waiting on you**, with the one holding up the most work first.
- **What's true on this board:** a card that keeps what the board has settled: your answers to agents' questions (what was asked, what you chose and what you turned down) and facts a finished job could back up from what it read. Every later job reads it first, so you are not asked the same thing twice.
- **Evidence check:** when a job ends, the facts its answer rests on are looked up in what the agents actually read. A green card says they are all backed; an amber card lists any fact nothing they read backs up, or that only an out-of-date file backs. It is a report: it never stops a job.
- **Your own code:** when a job is about one of your own code bases, the agents check what they write about it in the code, and a file on the board that describes that code gets marked out of date when the code has changed since.
- **Reports as pages:** every Markdown file an agent saves gets a web page beside it, ready to open, print or send.
- **Share a board to look at:** in a board's menu, **Share this board** with named people by email. They can open that board and look at it, and nothing else. This needs Cloudflare Access in front of the app (see [Sharing boards](#sharing-boards)).
- **Your models, your choice:** in Settings (the gear), pick the model for each job (voice, agents, builders, vision): a model server on your own machine, or OpenAI, xAI or Anthropic with your own key. Keys stay on your server. To use your own model server, pick **Your own** on the welcome screen, or add its address under **Your own model servers** in Settings (anything that serves `/v1/models` the OpenAI way: Ollama, LM Studio, vLLM, llama.cpp); its models then show in each job's list.
- **Connected apps:** in Settings, under **Connected apps**, agents can use your Gmail, Google Drive and Google Calendar, and any MCP tool server you add by address. Nothing goes through a middleman: Clewbert talks to Google directly through a sign-in app you make once in your own Google Cloud account (Settings walks you through it, about 10 minutes, with a link for each step). Reading and searching run on their own; sending an email, adding a calendar event or any tool that changes something waits for your yes on the board. Each board can switch connected apps off. Google only sends you back to an https address or to localhost, so connect Google from `http://localhost:<port>` or from behind https.
- **Miro import:** New board > Import from Miro.
- **On X too:** [Clewbert for X](https://github.com/ianpilon/clewbert-for-x), the companion Chrome extension, shows which of your boards each post fits and sends any post to a board with your instructions for an agent. See [below](#companion-clewbert-for-x).

## What it looks like

All of these come from one real job on the made-up **Plan a team offsite** example board, run on a model on a local
machine, not a cloud service: "Find three venues that fit our goals and limits, with prices, and recommend one. Before you recommend one, ask
me which week in June we prefer."

**A team at work.** The Lead designed a team of four for this job (the chart at the top). Each teammate's part is its
own frame on the board, joined to the Lead's answer by an arrow.

![A job on the board: the Team for this job chart with a Lead and four teammates, the Lead's answer on the left, and each teammate's part in its own frame, joined by arrows](docs/team-at-work.jpg)

**Questions as cards.** The team needed a decision, so the question came up as a card under its answer, with choices to
tap. The job waits there until you choose.

<img src="docs/question-card.png" width="520" alt="The end of the Lead's answer, then a card: The team needs your call. Which week in June should we aim for? Three choices to tap, and a box to type something else">

**Waiting on you.** The same question on the Agents screen, which lists every question waiting for you on any board.

<img src="docs/waiting-on-you.png" width="620" alt="The Agents screen: Waiting on you, 1. The week question, what the job is for, and which board it is on">

**What's true on this board.** Your answer went on the card the moment you tapped it: what was asked, what you chose,
and what you turned down. When the job ended it added the facts it could back up, and what is still open.

<img src="docs/whats-true.png" width="460" alt="The What's true on this board card: your choice of the second week of June, two facts from the team, and two lines under Not decided yet">

**Evidence check.** At the end of the job, the facts its answer rests on were looked up in what the team read. Here 7 of
12 were not backed by anything it read, so the card lists them for you to check. It is a report: it never stops a job.

<img src="docs/evidence-check.png" width="660" alt="The Evidence check: 7 of 12 facts this answer rests on are not backed by anything the team read, then the list of them">

**Hand a card to a teammate.** Select any card and press the people button: pick the whole team, or one teammate to
rewrite just that card.

<img src="docs/hand-a-card.png" width="620" alt="A selected sticky note with the people button pressed: Hand this card to: Whole team, Lead, Researcher, Writer">

**The Teams switch** in Settings, and **Share this board** in a board's menu:

<img src="docs/teams-switch.png" width="400" alt="Settings: Teams, a Lead and teammates, or one agent, switched on"> <img src="docs/share-board.png" width="340" alt="Share this board: people you add can open this board and look at it, with a box for their email address">

## Run it

Needs macOS (pictures and PDFs are read with Apple's on-device text recognition) and the Python that comes with it. No packages to install.

Optional: phone notifications from your agents (install Clewbert as an app on your phone from the browser menu) need one package, `pip3 install cryptography`. Everything else runs without it.

```
mkdir -p bin && swiftc -O tools/textof.swift -o bin/textof
python3 server.py 8135 ~/clewbert-data
```

Open http://localhost:8135. The first screen asks for one key: **xAI** or **OpenAI** (Clewbert thinks, hears and talks
with it) or **Anthropic** (it thinks; hearing and speaking use Clewbert's own voice, below). The key is checked before
you can go on, every job gets a model from it, and Clewbert starts listening on the Start here board.

**Clewbert's own voice.** Free, open-source models that run in your browser on the graphics chip: Moonshine hears
(MIT) and Kokoro speaks (Apache 2.0). They download once, about 480 MB, and the browser keeps them; what you say never
leaves your computer. It is used with an Anthropic key, and anyone can choose it on the welcome screen or in the voice
card's menu. Chrome or Edge on a recent computer keeps up with a conversation; without WebGPU it works, but slowly. Change models or voices later with the gear (Settings).

The first time it runs, the data folder gets three example boards in an Examples space: **Start here** (a tour of
the app, with a PDF, a Markdown file, a picture, and YouTube and GitHub link cards, and a "Build your first team" button:
Clewbert talks you through building your first agent team out loud, then the team writes a one-page plan for your first
week while you watch), **Product launch brainstorm** (messy research to make sense of) and **Plan a team offsite** (a job ready
for the agent team). Their content is made up. Change them or delete them; deleted ones do not come back.

## Settings at startup (optional)

| Variable | What it is |
|---|---|
| `CANVAS_MODEL_URL`, `CANVAS_MODEL` | A chat/completions model on your own machine (Ollama, LM Studio, vLLM...) for the voice |
| `AGENT_MODEL_URL`, `AGENT_MODEL` | The same for the agents (it must support tool calls) |
| `AGENT_CODE_MODELS` | Stronger models for the Developer and designers: `url|model;url|model`, tried in order |
| `AGENT_VISION_MODEL_URL`, `AGENT_VISION_MODEL` | A model that can see, to check demo screenshots |
| `AGENT_WORKERS` | Tasks at once (default 3) |
| `SEARXNG_URL` | Your own SearXNG for web search (json format on) |
| `BROWSER_URL`, `BROWSER_TOKEN` | A real browser for agents: run `browser/service.py PORT` on any machine with Playwright and Lightpanda (see below) |
| `BOX_URL`, `BOX_TOKEN_FILE` | A computer of its own for the Engineer: run `box/service.py PORT` on a machine with Docker that does not hold your boards (build the image once with `docker build -t ccbox:1 box/`, start it with `BOX_TOKEN` set). One sealed container per job, with the public internet and nothing else in reach. Without it the Engineer keeps only its shut-in terminal |
| `CANVAS_TTS_URL` | Your own text-to-speech server (otherwise the OpenAI or xAI key speaks) |
| `LIVE_VOICE_URL`, `LIVE_VOICE_VOICE`, `LIVE_VOICE_VOICES` | Experimental live voice (it hears you while it talks, and you can talk over it): the WebSocket address of a GPT-Live style voice gateway, the default voice, and a comma list of voices. The gateway must also accept `session.say.append` (speak this text word for word) and `session.output.stop`. Leave unset and nothing changes: the switch does not appear |
| `CF_ACCESS_TEAM`, `CF_ACCESS_AUD` | If the app sits behind Cloudflare Access |

Choices made in Settings win over these. Hearing and speaking use the OpenAI or xAI key, or Clewbert's own voice.
If you set `CANVAS_TTS_URL`, Clewbert uses your own services instead: that speech server, and a speech-to-text service
at `/ears` next to the app.

**A browser for the agents.** Agents read most pages without one. For pages that need JavaScript or turn the plain
reader away, they use [Lightpanda](https://github.com/lightpanda-io/browser), a light browser that only reads; to click,
type or show you a page, they use Chromium. On the machine that will run the browser, in the Clewbert folder:

```
pip3 install playwright && python3 -m playwright install chromium
curl -fsSL https://pkg.lightpanda.io/install.sh | LIGHTPANDA_DIR=browser/lightpanda bash
BROWSER_TOKEN=<a secret you choose> python3 browser/service.py 8790
```

The second line needs `jq`, and works on Linux and macOS (on Windows, use WSL2). If Lightpanda is already somewhere else,
set `LIGHTPANDA` to its full path when you start the service. Then start Clewbert with
`BROWSER_URL=http://<that machine>:8790` and the same `BROWSER_TOKEN`. Without Lightpanda the browser still works, but
agents miss some pages. Clewbert turns off Lightpanda's usage reporting.

**Keep it private.** The key is stored on the machine that runs Clewbert. If you put Clewbert on the internet, put a
sign-in in front of it (Cloudflare Access is supported), or anyone who finds it can use your key.

## Sharing boards

Shared boards are opened at `/shared/` on your app's address. They need Cloudflare Access in front of the app: add a
second Access application for the `/shared` path that lets people sign in with a one-time code sent to their email.
Clewbert itself decides what each signed-in person sees, so a guest sees only the boards shared with their address,
can change nothing, and reaches no other part of the app. In the data folder, `shares.json` holds who may see what:

```json
{"owners": ["you@example.com"], "aud": ["<the audience tag of the /shared Access application>"], "boards": {}}
```

Put your own address under `owners` and the application's audience tag under `aud`; Clewbert fills in `boards` as you
share. `tools/test_sharing.py` checks the wall on a throwaway copy.

## Your data

Everything is stored as plain files in the data folder you pass to `server.py`: boards, pictures, files, agent runs,
conversations, `settings.json` (your provider keys) and `integrations.json` (your Google sign-in and tool server keys), both readable only by your user account. `backup.sh` makes a nightly copy.

## Licence

Apache License 2.0. See `LICENSE` and `NOTICE`.

## Phone widget (Android)

An "Ask" bar for the phone's home screen, like the Google bar but for your boards: tap the words for the search box, the mic for the voice, the bulb for the task list, with a live line of waiting questions, running tasks and finished work. Install the `.apk` from the [releases page](https://github.com/ianpilon/clewbert/releases); the setup and build steps are in [widget/android/README.md](widget/android/README.md). Settings > Phone widget shows the address and the token to enter. Prefer a plain icon? Chrome's menu, Add to Home screen, works as before.

## Companion: Clewbert for X

[Clewbert for X](https://github.com/ianpilon/clewbert-for-x) is a Chrome extension that brings your boards into your X feed. Under each post it shows three bars you can read at a glance (real information, self-promotion, and how well the post fits one of your boards), a remix idea for the board it fits, and any post idea, lead or market signal. **Work with this** sends the post to a board with your own instructions (or a one-click fact-check), and you follow the agents' work from X until **View result** opens it under the post.

![Clewbert for X under three posts on X: a useful build that fits a board, a paid pitch, and a passing hello (synthetic examples)](docs/clewbert-for-x.png)

What Clewbert gives it:

- **Board matching** (`POST api/feed/match`): for a post you stop on, which of the boards you watch it fits and why, on the model on your own machine when there is one (a local model picked for the voice in Settings, or `CANVAS_MODEL_URL`), else the model Settings picks for the voice. With a local model, board contents never leave your machine.
- **A Temporary space** (`GET api/feed/temp`): quick research from X lands on boards in a space called "Temporary (deleted after 7 days)". A board there goes to the trash (which is not erased) 7 days after it was made, unless an agent is still working on it. Drag a board out of the space to keep it.
- Its usual board and task calls, for saving posts and starting jobs.

To connect it: install the extension (its README has the steps), then in its menu, under **Your Clewbert**, enter this server's address (for example `http://localhost:8135`) and press **Allow access**. If Clewbert sits behind Cloudflare Access, also add a Cloudflare service token there.

