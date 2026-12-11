// The page at https://talk-to-the-hand_hackathons.viamapplications.com. Viam hosts it (see "applications" in
// meta.json), signs people in and lets them pick a machine. All this does is listen, pass on, and show.

import { GenericServiceClient, MachineConnectionEvent, StreamClient, createRobotClient } from "https://cdn.jsdelivr.net/npm/@viamrobotics/sdk@0.80.1/dist/main.es.js";

const SERVICE = "simjam-test";
const CAMERA = "overview-cam";
const IDEAS = [
  { say: "Stack the blocks!" },
  { say: "Please stack the blocks" },
  { say: "Please put the fruit in the basket" },
  { say: "Please put the donut on the soda" },
  { say: "Please build a traffic light" },
  { say: "Please tidy up" },
  { say: "Please take a bow" },
  { say: "请把水果放进篮子" },
  { say: "Please build a traffic light", gremlin: "thief" },
  { say: "Please build a traffic light", gremlin: "bump" },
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
  return new GenericServiceClient(machine, SERVICE);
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

function speak(text) {
  speechSynthesis.cancel();
  speechSynthesis.speak(Object.assign(new SpeechSynthesisUtterance(text), { lang: "en-US", rate: 1.05 }));
}

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);

let robot; // promise of the service, once we're connected
let busy = false;

/** Pass on what somebody said, show what the robot is up to, then what the referee made of it. */
async function order(command) {
  if (busy) return speak("One thing at a time.");
  busy = true;
  bubble("you", command.say, command.gremlin ? `😈 with a ${command.gremlin} about` : "");
  const answer = bubble("busy", "…");
  try {
    const hand = await robot;
    const round = hand.doCommand({ command: "run", ...command }, { timeoutMs: 300_000 });
    let over = false;
    const end = () => (over = true);
    round.then(end, end);
    while (!over) {
      const { running, diary } = await hand.doCommand({ command: "status" });
      if (running && !over && diary?.length > 1) write(answer, `${capital(diary.at(-1))}…`);
      await Promise.race([round.then(end, end), sleep(600)]);
    }
    verdict(answer, await round);
  } catch (error) {
    answer.classList.add("fail");
    write(answer, "Something broke", error.message);
    throw error;
  } finally {
    answer.classList.remove("busy");
    busy = false;
  }
}

function verdict(answer, { passed, polite, why, summary, metrics }) {
  if (passed && !polite) {
    write(answer, "Talk to the hand.", "What's the magic word?");
    $("palm").classList.remove("up");
    void $("palm").offsetWidth; // so that it starts over
    $("palm").classList.add("up");
    return speak("Talk to the hand.");
  }
  answer.classList.add(passed ? "pass" : "fail");
  write(answer, passed ? `✓ Pass, in ${Math.round(metrics.run_time_s)} seconds` : "✗ Fail", capital(why ?? summary.replace(/^FAIL: /, "")));
  speak(passed ? "There you go." : "Oops.");
}

async function newTable() {
  const answer = bubble("", "Laying the table…");
  const { seed } = await (await robot).doCommand({ command: "reset" });
  write(answer, "New table!", `Number ${seed}`);
}

// Listening

function listen() {
  const Ear = window.SpeechRecognition ?? window.webkitSpeechRecognition;
  if (!Ear) return void ($("mic").hidden = true);
  const ear = Object.assign(new Ear(), { interimResults: true });
  ear.onstart = () => document.body.classList.add("listening");
  ear.onresult = ({ results }) => ($("say").value = [...results].map(([best]) => best.transcript).join(""));
  ear.onerror = ({ error }) => error === "no-speech" || error === "aborted" || bubble("fail", "I can't hear you", error);
  ear.onend = () => {
    document.body.classList.remove("listening");
    document.forms[0].requestSubmit();
  };
  $("mic").onclick = () => {
    if (document.body.classList.contains("listening")) return ear.stop();
    speechSynthesis.cancel();
    $("say").value = "";
    ear.lang = $("tongue").value;
    ear.start();
  };
}

// Off we go

window.addEventListener("unhandledrejection", ({ reason }) => console.error(reason));
if (navigator.language.startsWith("zh")) $("tongue").value = "zh-CN";
for (const idea of IDEAS) {
  const chip = Object.assign(document.createElement("button"), { className: "glass", textContent: idea.gremlin ? `😈 ${capital(idea.gremlin)}` : idea.say });
  chip.onclick = () => order(idea);
  $("ideas").append(chip);
}
document.forms[0].onsubmit = (event) => {
  event.preventDefault();
  const say = $("say").value.trim();
  $("say").value = "";
  if (say) order({ say });
};
$("again").onclick = newTable;
listen();

robot = connect();
robot.then(
  () => bubble("", "Hi! Tell me what to do.", "Mind your manners."),
  (error) => {
    show("off", "Offline");
    bubble("fail", error instanceof NoMachineError ? "Which robot?" : "I can't reach the robot", error.message);
  },
);
