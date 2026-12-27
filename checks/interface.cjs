// Test the shipped HTML and script in an isolated DOM, with synthetic files.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {JSDOM} = require("jsdom");
const dom = new JSDOM(fs.readFileSync("web/index.html", "utf8"), {
  runScripts: "outside-only",
  url: "http://localhost/"
});
const {window} = dom;
const {document} = window;
const get = id => document.getElementById(id);
window.matchMedia = () => ({matches: false});
const requests = [];
window.fetch = async (path, options) => {
  const name = options.body.name;
  // Capture this request's ID before either parallel response is consumed.
  const id = String(requests.push([name, path]));
  const ok = name !== "broken.csv";
  return {
    ok,
    json: async () => ok
      ? {id, name: name.split(".")[0] + ".json", rows: 1, size: 15}
      : {error: "Missing CSV header row"}
  };
};
window.eval(fs.readFileSync("web/app.js", "utf8"));

function drop(...names) {
  const event = new window.Event("drop", {cancelable: true});
  event.dataTransfer = {files: names.map(name => new window.File(["test"], name))};
  window.dispatchEvent(event);
}

async function check() {
  assert(get("convert").disabled);
  get("samples").click();
  assert.equal(get("items").children.length, 2);
  get("clear").click();
  get("theme").click();
  assert(document.documentElement.classList.contains("dark"));
  drop("one.csv", "two.XLSX", "three.json", "broken.csv", "notes.txt");
  assert.match(get("notice").textContent, /notes.txt/);
  assert.match(get("items").textContent, /Skipped/);
  assert(!get("sheetBox").hidden);
  get("sheet").value = "Work orders";
  const run = get("convert").onclick();
  get("stop").click();
  await run;
  assert.equal(requests.length, 2);
  assert.match(requests[1][1], /sheet=Work\+orders/);
  assert.match(get("status").textContent, /Paused/);
  await get("convert").onclick();
  assert.equal(requests.length, 3);
  assert.match(get("items").textContent, /Missing CSV header/);
  assert.equal(get("progress").value, 3);
  assert.match(get("bundle").href, /archive\?id=1&id=2/);
  assert.equal(document.querySelectorAll("li a[download]").length, 2);
  await get("convert").onclick();
  assert.equal(requests.length, 4);
  assert.equal(requests[3][0], "broken.csv");
  console.log("Drop, sample files, pause, resume, worksheet, errors, retry and ZIP passed.");
}

check().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
