const roomsEl = document.getElementById("rooms");
const statusEl = document.getElementById("status");
const bannerEl = document.getElementById("banner");
const template = document.getElementById("component");
const nbtInput = document.getElementById("nbt");
const editButton = document.getElementById("edit");
const MOODS = ["locmood", "timedmood", "genmood"];
const cards = new Map();
let readOnly = true;
let editing = false;
let current = { rooms: [], favourites: [] };

async function load() {
  const response = await fetch("api/state");
  current = await response.json();
  readOnly = current.readOnly;
  bannerEl.hidden = !readOnly;
  setConnected(current.connected);
  render();
}

function render() {
  cards.clear();
  document.body.classList.toggle("editing", editing);
  editButton.textContent = editing ? "Done" : "Edit";
  const sections = [];
  const favourites = visible(current.favourites);
  if (favourites.length) {
    sections.push(renderSection("★ Favourites", favourites.map((c, i) =>
      renderComponent(c, editing && moveButtons(i, favourites.length, (delta) => moveFavourite(i, delta))))));
  }
  current.rooms.forEach((room, roomIndex) => {
    const components = visible(room.components);
    if (!components.length) return;
    const cardsInRoom = components.map((c, i) =>
      renderComponent(c, editing && moveButtons(i, components.length, (delta) => moveComponent(roomIndex, i, delta))));
    const roomMoves = editing && moveButtons(roomIndex, current.rooms.length, (delta) => moveRoom(roomIndex, delta));
    sections.push(renderSection(room.name, cardsInRoom, roomMoves));
  });
  roomsEl.replaceChildren(...sections);
  if (!current.rooms.length) roomsEl.textContent = "No components configured yet: upload a PROSOFT .nbt file or edit config.yaml.";
  else if (!sections.length) roomsEl.textContent = "All components are hidden: tap Edit to show them again.";
}

const visible = (components) => (editing ? components : components.filter((c) => !c.hidden));

function renderSection(name, children, tools) {
  const section = document.createElement("section");
  const title = document.createElement("h2");
  title.append(name);
  if (tools) title.append(tools);
  const grid = document.createElement("div");
  grid.className = "grid";
  grid.append(...children);
  section.append(title, grid);
  return section;
}

function renderComponent(component, moves) {
  const card = template.content.firstElementChild.cloneNode(true);
  const button = card.querySelector(".switch");
  const slider = card.querySelector(".slider");
  card.querySelector(".name").textContent = component.name;
  button.disabled = readOnly || editing;
  slider.disabled = readOnly || editing;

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

  if (editing) {
    card.classList.toggle("is-hidden", component.hidden);
    const tools = document.createElement("div");
    tools.className = "tools";
    tools.append(
      toolButton(component.hidden ? "Show" : "Hide", component.hidden ? "🙈" : "👁", () => toggle("hidden", component.key)),
      toolButton(component.favourite ? "Remove from favourites" : "Add to favourites", component.favourite ? "★" : "☆",
        () => toggle("favourites", component.key)),
      moves,
    );
    card.append(tools);
  }

  card.dataset.type = component.type;
  if (!cards.has(component.key)) cards.set(component.key, []);
  cards.get(component.key).push(card);
  updateCard(card, component.state);
  return card;
}

function toolButton(label, text, onclick, disabled = false) {
  const button = document.createElement("button");
  button.className = "tool";
  button.type = "button";
  button.textContent = text;
  button.title = label;
  button.setAttribute("aria-label", label);
  button.disabled = disabled;
  button.onclick = onclick;
  return button;
}

function moveButtons(index, count, move) {
  const group = document.createElement("span");
  group.className = "moves";
  group.append(
    toolButton("Move up", "↑", () => move(-1), index === 0),
    toolButton("Move down", "↓", () => move(1), index === count - 1),
  );
  return group;
}

function currentView() {
  const all = current.rooms.flatMap((room) => room.components);
  return {
    hidden: all.filter((c) => c.hidden).map((c) => c.key),
    favourites: current.favourites.map((c) => c.key),
    rooms: current.rooms.map((room) => room.name),
    components: all.map((c) => c.key),
  };
}

function swap(list, index, delta) {
  const target = index + delta;
  [list[index], list[target]] = [list[target], list[index]];
}

function toggle(field, key) {
  const view = currentView();
  view[field] = view[field].includes(key) ? view[field].filter((k) => k !== key) : [...view[field], key];
  saveView(view);
}

function moveFavourite(index, delta) {
  const view = currentView();
  swap(view.favourites, index, delta);
  saveView(view);
}

function moveRoom(index, delta) {
  swap(current.rooms, index, delta);
  saveView(currentView());
}

function moveComponent(roomIndex, index, delta) {
  swap(current.rooms[roomIndex].components, index, delta);
  saveView(currentView());
}

async function saveView(view) {
  const response = await fetch("api/view", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(view),
  });
  if (!response.ok) alert(`Saving the view failed: ${(await response.json().catch(() => ({}))).detail ?? response.statusText}`);
  await load();
}

const isOn = (card) => card.querySelector(".switch").getAttribute("aria-pressed") === "true";

function update(key, state) {
  for (const card of cards.get(key) ?? []) updateCard(card, state);
  for (const component of [...current.favourites, ...current.rooms.flatMap((room) => room.components)]) {
    if (component.key === key) component.state = state;
  }
}

function updateCard(card, state) {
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
    } else if (key === "config" || key === "view") {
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
editButton.onclick = () => {
  editing = !editing;
  render();
};
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && load());
load().finally(connectSocket);
