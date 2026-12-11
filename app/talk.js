// The page at https://talk-to-the-hand_hackathons.viamapplications.com. Viam hosts it (see "applications" in
// meta.json), signs people in and lets them pick a machine. All this does is listen, pass on, and show.

import { ArmClient, GenericServiceClient, MachineConnectionEvent, StreamClient, createRobotClient } from "https://cdn.jsdelivr.net/npm/@viamrobotics/sdk@0.80.1/dist/main.es.js";

const SERVICE = "simjam-test";
const CAMERA = "overview-cam";
const CRANE = "crane"; // the camera rides on it
const VIEW = { pan: -0.2384, tilt: 0.3991, dolly: 0 }; // radians, radians, metres: how the crane starts out
const IDEAS = [
  { say: "Please stack the blocks" },
  { say: "Please put the fruit in the basket" },
  { say: "Please make a rainbow" },
  { say: "Please put the donut on the soda" },
  { say: "Please make a smiley face" },
  { say: "Please solve the Tower of Hanoi" },
  { say: "Please tidy up" },
  { say: "Please pour the basket into the bin" },
  { say: "Please sort the blocks by size" },
  { say: "Please press the red block" },
  { say: "请鞠个躬" },
  { say: "Please make a V for Viam" },
  { label: "😈 Let a thief in", say: "Please build a traffic light", gremlin: "thief" },
  { label: "😈 Bump it", say: "Please build a traffic light", gremlin: "bump" },
  { label: "🎓 Final exam", say: "Please sit your exam", command: "exam" },
];

export class NoMachineError extends Error {}

const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

// Connecting

/** Which machine to talk to: Viam says so in a cookie named after the machine in the address. */
export function machineFromCookie(path, cookies) {
  const id = path.split("/")[2] ?? "";
  const cookie = cookies.split("; ").find((c) => id && c.startsWith(`${id}=`));
  if (!cookie) throw new NoMachineError("Open me from Viam, so that I know which robot to talk to.");
  const { hostname, credentials } = JSON.parse(decodeURIComponent(cookie.slice(id.length + 1)));
  return { host: hostname, credentials, signalingAddress: "https://app.viam.com:443" };
}

function show(state, text) {
  $("state").className = `glass ${state}`;
  $("state").firstElementChild.textContent = text;
}

async function connect() {
  const machine = await createRobotClient(machineFromCookie(location.pathname, document.cookie));
  const look = async () => {
    $("eye").srcObject = await new StreamClient(machine).getStream(CAMERA);
    show("on", "Online");
  };
  machine.on(MachineConnectionEvent.CONNECTED, look);
  machine.on(MachineConnectionEvent.DISCONNECTED, () => show("off", "Reconnecting…"));
  await look();
  lookAround(new ArmClient(machine, CRANE));
  return new GenericServiceClient(machine, SERVICE);
}

/** The wrist camera's last picture, with everything the robot recognised marked on it. */
async function peek(hand) {
  const { picture } = await hand.doCommand({ command: "eye" });
  $("seen").src = `data:image/jpeg;base64,${picture}`;
  $("lookout").hidden = false;
}

// Looking around

let aim = () => {}; // point the camera where `view` says, once we're connected
let view = { ...VIEW };

const within = (low, x, high) => Math.min(high, Math.max(low, x));

/** Drag to walk around the table, scroll to get closer, double-click to go back. */
function lookAround(crane) {
  let [swinging, again] = [false, false];
  aim = async () => {
    again = swinging;
    if (swinging) return;
    swinging = true;
    try {
      await crane.doCommand({ command: "set_joint_targets_radians", values: [view.pan, view.tilt, view.dolly] });
    } finally {
      swinging = false;
    }
    if (again) aim();
  };
  const turn = (pan, tilt, dolly) => {
    view = { pan: within(-1.6, view.pan + pan, 1.6), tilt: within(0.08, view.tilt + tilt, 1.45), dolly: within(-0.5, view.dolly + dolly, 1.1) };
    aim();
  };
  const eye = $("eye");
  eye.onpointerdown = ({ pointerId }) => eye.setPointerCapture(pointerId);
  eye.onpointermove = ({ buttons, movementX, movementY }) => buttons && turn(-0.006 * movementX, 0.004 * movementY, 0);
  eye.addEventListener("wheel", ({ deltaY }) => turn(0, 0, -0.001 * deltaY), { passive: true });
  eye.ondblclick = () => ((view = { ...VIEW }), aim());
  aim();
}

// Talking

function bubble(who, text, small = "") {
  const it = document.createElement("div");
  it.className = `bubble glass ${who}`;
  $("chat").append(it);
  while ($("chat").children.length > 8) $("chat").firstElementChild.remove();
  return write(it, text, small);
}

function write(it, text, small = "") {
  it.textContent = text;
  if (small) it.append(Object.assign(document.createElement("small"), { textContent: small }));
  return it;
}

/** The nicest voice this computer has for the language: a premium or enhanced one if there is one. */
function voice(lang) {
  const all = speechSynthesis.getVoices().filter((v) => v.lang.replace("_", "-").startsWith(lang.slice(0, 2)));
  const rank = (v) => [/premium/i, /enhanced/i, /siri/i, /samantha|ava|allison|tingting|meijia/i, /google/i].findIndex((r) => r.test(v.name));
  return all.sort((a, b) => ((rank(a) + 6) % 6) - ((rank(b) + 6) % 6))[0];
}

function speak(text) {
  speechSynthesis.cancel();
  const lang = $("tongue").value;
  speechSynthesis.speak(Object.assign(new SpeechSynthesisUtterance(text), { voice: voice(lang), lang, rate: 1.0, pitch: 1.05 }));
}

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);

let robot; // promise of the service, once we're connected
let busy = false;

/** Pass on what somebody said, show what the robot is up to, then what the referee made of it. */
async function order({ label, ...command }) {
  if (busy) return speak("One thing at a time.");
  busy = true;
  bubble("you", command.say, command.gremlin ? `😈 with a ${command.gremlin} about` : "");
  const answer = bubble("busy", "…");
  try {
    const hand = await robot;
    // The brain is a big model: it sees the picture, the map and the manual, and plans with the same few moves.
    // No key: the robot does what it understands itself, and the Viam app's own AI assistant (free) does the rest.
    const planned = command.goal || command.moves || command.command || command.gremlin || !localStorage.getItem("openrouter-key");
    let result = planned ? await play(hand, command, answer) : null;
    for (let tries = 0; !planned && tries < 3 && !result?.passed; tries++) {
      write(answer, tries ? "🧠 Trying another way…" : "🧠 Thinking…", $("brain").selectedOptions[0].textContent.slice(3));
      const plan = await think(hand, command.say, result);
      write(answer, `🧠 ${capital(plan.why ?? "here goes")}…`);
      result = await play(hand, { ...command, goal: plan.goal, moves: plan.moves }, answer);
    }
    if (planned && !localStorage.getItem("openrouter-key") && /know how to do/.test(result.summary)) {
      const ask = `Read simjam-test's notes, then: ${command.say}`;
      write(answer, "🧠 That's one for Astra", "In the Viam app, on this machine's page, click AI assistant (bottom right), pick Astra, and paste.");
      const copy = Object.assign(document.createElement("button"), { className: "glass copy", textContent: "📋 Copy for Astra" });
      copy.onclick = async () => {
        await navigator.clipboard.writeText(ask);
        copy.textContent = "✓ Copied";
      };
      answer.append(copy);
      return speak($("tongue").value.startsWith("zh") ? "这个交给 Astra 吧。" : "That one's for Astra.");
    }
    verdict(answer, result);
  } catch (error) {
    answer.classList.add("fail");
    write(answer, "Something broke", error.message);
    throw error;
  } finally {
    answer.classList.remove("busy");
    busy = false;
  }
}

/** One round on the robot, telling as it goes what it's up to. */
async function play(hand, command, answer) {
  const round = hand.doCommand({ command: "run", ...command }, { timeoutMs: 1_000_000 });
  let over = false;
  const end = () => (over = true);
  round.then(end, end);
  while (!over) {
    const { running, diary } = await hand.doCommand({ command: "status" });
    if (running && !over && diary?.length > 1) write(answer, `${capital(diary.at(-1))}…`);
    await peek(hand);
    await Promise.race([round.then(end, end), sleep(600)]);
  }
  await peek(hand);
  return round;
}

export class BrainError extends Error {}


/** Ask a big model what to do: it sees what the robot sees, and answers with a goal or moves from the manual. */
async function think(hand, said, last) {
  const key = localStorage.getItem("openrouter-key");
  if (!key) throw new BrainError("No OpenRouter key: add one from the 🧠 menu.");
  const [manual, map, { picture }] = await Promise.all([hand.doCommand({ command: "help" }), hand.doCommand({ command: "look" }), hand.doCommand({ command: "eye" })]);
  const ask = [
    "You are the brain of a robot arm. Here is its manual, what it sees now (map, in mm), and its wrist camera's picture.",
    `MANUAL: ${JSON.stringify(manual)}`,
    `SEES: ${JSON.stringify(map)}`,
    last ? `YOUR LAST TRY FAILED: ${JSON.stringify({ summary: last.summary, diary: last.diary })}` : "",
    `The person said: ${JSON.stringify(said)}`,
    'Work out what they want, whatever the things are: SEES.objects lists everything on the table, known or not, and the picture shows them. Reply with JSON only: {"why": "<a few words to tell them>", "goal": [...]} or {"why": ..., "moves": [...], "goal": [...]}, using only what the manual allows. A goal alone works for things in SEES.things; for anything else, give moves (pick by x, y), and a goal for the referee to check, naming things as listed in the manual under things and clutter.',
  ].join("\n\n");
  const reply = await fetch("https://openrouter.ai/api/v1/chat/completions", {
    method: "POST",
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      model: $("brain").value,
      response_format: { type: "json_object" },
      messages: [{ role: "user", content: [{ type: "text", text: ask }, { type: "image_url", image_url: { url: `data:image/jpeg;base64,${picture}` } }] }],
    }),
  });
  if (reply.status === 401) localStorage.removeItem("openrouter-key");
  if (!reply.ok) throw new BrainError(`OpenRouter said ${reply.status}: ${(await reply.text()).slice(0, 200)}`);
  const text = (await reply.json()).choices?.[0]?.message?.content ?? "";
  const plan = JSON.parse(text.slice(text.indexOf("{"), text.lastIndexOf("}") + 1));
  if (!plan.goal && !plan.moves) throw new BrainError(`The model gave no goal or moves: ${text.slice(0, 200)}`);
  return plan;
}

function verdict(answer, { passed, why, summary, metrics }) {
  answer.classList.add(passed ? "pass" : "fail");
  write(answer, passed ? `✓ Pass, in ${Math.round(metrics.run_time_s)} seconds` : "✗ Fail", capital((why ?? summary.replace(/^FAIL: /, "")).replace(/ Chatbots: .*/, "")));
  const chinese = $("tongue").value.startsWith("zh");
  speak(passed ? (chinese ? "好了！" : "All done!") : chinese ? "哎呀，没做成。" : "Hmm, that didn't work.");
}

async function newTable() {
  const answer = bubble("", "Laying the table…");
  const { seed } = await (await robot).doCommand({ command: "reset" });
  write(answer, "New table!", `Number ${seed}`);
  aim(); // a reset puts the camera back as well
  await peek(await robot);
}

// Listening

const WORDS = /\b(please|stack|put|pick|make|tidy|swap|line|point|wave|bow|blocks?|red|yellow|green|blue|orange|plum|donut|soda|fruit|basket|bin|rainbow|pyramid|smiley|tower)\b|请|叠|放|积木|水果|篮子|桶|彩虹/gi;

/** Of the things the microphone may have heard, the one that sounds most like a job for the robot. */
function likeliest(guesses) {
  const score = (text) => (text.match(WORDS) ?? []).length;
  return [...guesses].map(({ transcript }) => transcript).reduce((best, next) => (score(next) > score(best) ? next : best));
}

/** Hold the mic button (or the space bar) to talk; let go to send. Pauses don't cut you off. */
function listen() {
  const Ear = window.SpeechRecognition ?? window.webkitSpeechRecognition;
  if (!Ear) return void ($("mic").hidden = true);
  const ear = Object.assign(new Ear(), { continuous: true, interimResults: true, maxAlternatives: 5 });
  let held = false; // the button is down: keep listening, however long the pauses
  let before = ""; // what was heard before the browser stopped listening by itself
  ear.onstart = () => document.body.classList.add("listening");
  ear.onresult = ({ results }) => ($("say").value = before + [...results].map(likeliest).join(""));
  ear.onerror = ({ error }) => {
    if (error === "no-speech" || error === "aborted") return;
    held = false; // no microphone, no permission, no network: don't try again and again
    bubble("fail", "I can't hear you", error);
  };
  ear.onend = () => {
    if (held) {
      before = $("say").value && `${$("say").value} `;
      return ear.start(); // the browser stopped by itself while the button is still down
    }
    document.body.classList.remove("listening");
    if ($("say").value.trim()) document.forms[0].requestSubmit();
  };
  const down = (event) => {
    event.preventDefault();
    if (held) return;
    held = true;
    before = "";
    speechSynthesis.cancel();
    $("say").value = "";
    ear.lang = $("tongue").value;
    if (event.pointerId !== undefined) $("mic").setPointerCapture(event.pointerId);
    if (!document.body.classList.contains("listening")) ear.start(); // else it starts again when the last one ends
  };
  const up = () => {
    if (!held) return;
    held = false;
    ear.stop(); // then onend sends what was heard
  };
  $("mic").onpointerdown = down;
  $("mic").onpointerup = $("mic").onpointercancel = $("mic").onlostpointercapture = up;
  $("mic").oncontextmenu = (event) => event.preventDefault(); // a long press on a phone
  const typing = () => ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);
  addEventListener("keydown", (event) => event.code === "Space" && !event.repeat && !typing() && down(event));
  addEventListener("keyup", (event) => event.code === "Space" && up());
}

// Off we go

window.addEventListener("unhandledrejection", ({ reason }) => console.error(reason));
if (navigator.language.startsWith("zh")) $("tongue").value = "zh-CN";
$("brain").value = localStorage.getItem("brain") || "openai/gpt-6.2-astra";
$("brain").onchange = () => {
  if ($("brain").value === "key") {
    const key = prompt("Your OpenRouter key. It stays in this browser and goes only to openrouter.ai.")?.trim();
    if (key) localStorage.setItem("openrouter-key", key);
  } else if ($("brain").value === "forget") {
    localStorage.removeItem("openrouter-key");
  } else {
    return localStorage.setItem("brain", $("brain").value);
  }
  $("brain").value = localStorage.getItem("brain") || "openai/gpt-6.2-astra";
};
for (const idea of IDEAS) {
  const chip = Object.assign(document.createElement("button"), { className: "glass", textContent: idea.label ?? idea.say });
  chip.onclick = () => {
    $("ideas").hidden = true;
    order(idea);
  };
  $("ideas").append(chip);
}
$("hints").onclick = () => ($("ideas").hidden = !$("ideas").hidden);
document.forms[0].onsubmit = (event) => {
  event.preventDefault();
  const say = $("say").value.trim();
  $("say").value = "";
  if (say) order({ say });
};
$("again").onclick = newTable;
listen();

robot = connect();
robot.then(peek).catch(console.error);
robot.then(
  () => bubble("", "Hi! Tell me what to do.", "Hold 🎤 (or the space bar) to talk, let go to send. Drag to look around."),
  (error) => {
    show("off", "Offline");
    bubble("fail", error instanceof NoMachineError ? "Which robot?" : "I can't reach the robot", error.message);
  },
);
