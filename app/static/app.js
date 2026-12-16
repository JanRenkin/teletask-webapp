const roomsEl = document.getElementById("rooms");
const statusEl = document.getElementById("status");
const bannerEl = document.getElementById("banner");
const template = document.getElementById("component");
const nbtInput = document.getElementById("nbt");
const MOODS = ["locmood", "timedmood", "genmood"];
const cards = new Map();
let readOnly = true;

async function load() {
  const response = await fetch("api/state");
  const data = await response.json();
  readOnly = data.readOnly;
  bannerEl.hidden = !readOnly;
  setConnected(data.connected);
  roomsEl.replaceChildren(...data.rooms.map(renderRoom));
  if (!data.rooms.length) roomsEl.textContent = "No components configured yet: upload a PROSOFT .nbt file or edit config.yaml.";
}

function renderRoom(room) {
  const section = document.createElement("section");
  const title = document.createElement("h2");
  title.textContent = room.name;
  const grid = document.createElement("div");
  grid.className = "grid";
  grid.append(...room.components.map(renderComponent));
  section.append(title, grid);
  return section;
}

function renderComponent(component) {
  const card = template.content.firstElementChild.cloneNode(true);
  const button = card.querySelector(".switch");
  const slider = card.querySelector(".slider");
  card.querySelector(".name").textContent = component.name;
  button.disabled = readOnly;
  slider.disabled = readOnly;

  if (MOODS.includes(component.type)) {
    button.classList.add("mood");
    button.textContent = component.name;
    card.querySelector(".label").hidden = true;
    button.onclick = () => send(component, { action: "toggle" });
  } else if (component.type === "dimmer") {
    card.classList.add("wide");
    slider.hidden = false;
    button.onclick = () => send(component, { action: isOn(card) ? "off" : "on" });
    slider.onchange = () => send(component, { level: Number(slider.value) });
  } else {
    button.onclick = () => send(component, { action: "toggle" });
  }

  card.dataset.type = component.type;
  cards.set(component.key, card);
  update(component.key, component.state);
  return card;
}

const isOn = (card) => card.querySelector(".switch").getAttribute("aria-pressed") === "true";

function update(key, state) {
  const card = cards.get(key);
  if (!card) return;
  const on = state !== null && state !== undefined && state > 0;
  card.querySelector(".switch").setAttribute("aria-pressed", String(on));
  const value = card.querySelector(".value");
  if (card.dataset.type === "dimmer") {
    if (state !== null && state !== undefined) card.querySelector(".slider").value = state;
    value.textContent = state === null || state === undefined ? "?" : `${state}%`;
  } else {
    value.textContent = state === null || state === undefined ? "?" : on ? "on" : "off";
  }
}

async function send(component, body) {
  const response = await fetch(`api/components/${component.type}/${component.number}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) alert((await response.json()).detail ?? response.statusText);
}

async function uploadNbt() {
  const file = nbtInput.files[0];
  nbtInput.value = "";
  if (!file || !confirm(`Replace the current configuration with ${file.name}?`)) return;
  const response = await fetch("api/config/nbt", {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) return alert(`Upload failed: ${result.detail ?? response.statusText}`);
  await load();
  alert(`Loaded ${result.components} components in ${result.rooms} groups.`);
}

function setConnected(connected) {
  statusEl.textContent = connected ? "connected" : "offline";
  statusEl.classList.toggle("ok", connected);
}

function connectSocket() {
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${location.host}${location.pathname.replace(/[^/]*$/, "")}ws`);
  socket.onmessage = (message) => {
    const { key, state } = JSON.parse(message.data);
    if (key === "connection") {
      setConnected(Boolean(state));
      if (state) load();
    } else if (key === "config") {
      load();
    } else {
      update(key, state);
    }
  };
  socket.onclose = () => {
    setConnected(false);
    setTimeout(() => load().then(connectSocket, connectSocket), 3000);
  };
}

nbtInput.onchange = uploadNbt;
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && load());
load().finally(connectSocket);
