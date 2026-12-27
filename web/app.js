"use strict";

const $ = id => document.getElementById(id);
const buttons = [...document.querySelectorAll("[data-format]")];
const formats = buttons.map(button => button.dataset.format);
let queue = [];
let target = "json";
let running = false;
let stopping = false;
let started = false;

function setTheme(dark) {
  document.documentElement.classList.toggle("dark", dark);
  $("theme").querySelector("use").setAttribute("href", dark ? "#sun" : "#moon");
  $("theme").setAttribute("aria-pressed", String(dark));
}
setTheme(window.matchMedia("(prefers-color-scheme: dark)").matches);
$("theme").onclick = () => setTheme(!document.documentElement.classList.contains("dark"));

function dialog(title, details, action, callback) {
  $("title").textContent = title;
  $("details").textContent = details;
  $("confirm").textContent = action;
  $("cancel").hidden = !callback;
  $("cancel").onclick = () => $("dialog").close();
  $("confirm").onclick = () => {
    $("dialog").close();
    if (callback) callback();
  };
  $("dialog").showModal();
}
$("helpBtn").onclick = () => dialog("How to convert files",
  "Choose files or drop them into the box. Pick one output format for the batch. Files already in that format are skipped.\n\nFor Excel input, leave the worksheet name empty to read the first sheet. Paste formulas as values before converting.\n\nDownload the results before clearing files or quitting. All processing happens on this computer.", "Got it");
$("quit").onclick = () => dialog("Quit My File Converter?",
  "Download any results you want to keep first. Quitting deletes temporary files and stops the local app.", "Quit", async () => {
    try {
      await fetch("/quit", {method:"POST"});
    } finally {
      document.querySelector("main").textContent = "The converter has stopped. You can close this tab.";
      document.querySelector("header").hidden = true;
    }
  });

function fileSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / 1048576).toFixed(1) + " MB";
}

function addFiles(files) {
  if (running || started) return;
  const rejected = [];
  for (const file of files) {
    const ext = file.name.split(".").pop().toLowerCase();
    if (!formats.includes(ext) || !file.name.includes(".")) {
      rejected.push(file.name);
      continue;
    }
    queue.push({file, ext, state:"ready"});
  }
  $("notice").textContent = "Unsupported files skipped: " + rejected.join(", ");
  $("notice").hidden = !rejected.length;
  if (queue.length && queue.every(item => item.ext === target)) {
    target = target === "json" ? "csv" : "json";
  }
  render();
}

$("drop").onclick = () => $("picker").click();
$("picker").onchange = () => {
  addFiles($("picker").files);
  $("picker").value = "";
};
window.addEventListener("dragover", event => {
  event.preventDefault();
  $("files").classList.toggle("drag", !started);
});
window.addEventListener("dragleave", event => {
  if (!event.relatedTarget) $("files").classList.remove("drag");
});
window.addEventListener("drop", event => {
  event.preventDefault();
  $("files").classList.remove("drag");
  addFiles(event.dataTransfer.files);
});
$("samples").onclick = () => addFiles([
  new File(['id,item,finish\n007,"حامل, هاتف",matte\n008,Desk stand,silk\n'], "inventory.csv"),
  new File(["order,quantity,paid\n0024,4,true\n0025,1,false\n"], "orders.csv")
]);

for (const button of buttons) {
  button.onclick = () => {
    target = button.dataset.format;
    render();
  };
}

function resultUrl(route, results) {
  const params = new URLSearchParams();
  results.forEach(item => params.append("id", item.result.id));
  return "/" + route + "?" + params;
}

function discard(items) {
  const results = items.filter(item => item.result);
  if (results.length) fetch(resultUrl("discard", results), {method:"POST"}).catch(() => {});
}

function clearQueue() {
  discard(queue);
  queue = [];
  started = false;
  $("sheet").value = "";
  $("notice").hidden = true;
  render();
}

$("clear").onclick = $("reset").onclick = () => {
  if (queue.some(item => item.result)) {
    dialog("Clear the batch?", "Undownloaded results will be lost. Files you already saved are unaffected.", "Clear batch", clearQueue);
  } else {
    clearQueue();
  }
};

function fileRow(item) {
  const li = document.createElement("li");
  // Only fixed markup and whitelisted format IDs go into the template.
  li.innerHTML = '<span class="tile ' + item.ext + '"><svg><use href="#' + item.ext +
    '"/></svg></span><div><strong dir="auto"></strong><small></small></div>';
  li.querySelector("strong").textContent = item.file.name;
  li.title = item.file.name;
  li.className = item.state;
  let info = fileSize(item.file.size);
  if (item.ext === target) info += " · Already " + target.toUpperCase() + " · Skipped";
  if (item.state === "active") info += " · Converting…";
  if (item.error) info = item.error;
  if (item.result) {
    const {name, rows, size} = item.result;
    info = name + " · " + rows + (rows === 1 ? " row" : " rows") + " · " + fileSize(size);
    const link = document.createElement("a");
    link.className = "icon";
    link.download = name;
    link.href = resultUrl("download", [item]);
    link.setAttribute("aria-label", "Download " + name);
    link.innerHTML = '<svg><use href="#download"/></svg>';
    li.append(link);
  }
  li.querySelector("small").textContent = info;
  if (!started) {
    const remove = document.createElement("button");
    remove.className = "icon";
    remove.setAttribute("aria-label", "Remove " + item.file.name);
    remove.innerHTML = '<svg><use href="#cross"/></svg>';
    remove.onclick = () => {
      queue = queue.filter(other => other !== item);
      addFiles([]);
    };
    li.append(remove);
  }
  return li;
}

function render() {
  const eligible = queue.filter(item => item.ext !== target);
  const completed = eligible.filter(item => item.result);
  const failed = eligible.filter(item => item.error).length;
  const finished = completed.length + failed;
  const remaining = eligible.length - finished;
  const filled = queue.length > 0;
  $("files").classList.toggle("filled", filled);
  $("queue").hidden = !filled;
  $("drop").hidden = started;
  $("samples").hidden = filled;
  $("queueTitle").textContent = queue.length + (queue.length === 1 ? " file" : " files");
  $("items").replaceChildren(...queue.map(fileRow));
  $("clear").hidden = started;
  $("quit").disabled = running;
  for (const button of buttons) {
    button.setAttribute("aria-pressed", String(button.dataset.format === target));
    button.disabled = started || (filled && queue.every(item => item.ext === button.dataset.format));
  }
  $("sheetBox").hidden = !eligible.some(item => item.ext === "xlsx");
  $("sheet").disabled = running || started && !failed && !remaining;
  $("progressBox").hidden = !started;
  $("progress").max = eligible.length || 1;
  $("progress").value = finished;
  let summary = completed.length + " of " + eligible.length + " converted";
  if (failed) summary += " · " + failed + " failed";
  if (remaining && !running && started) summary += " · Paused";
  $("status").textContent = summary;
  $("stop").hidden = !running || !eligible.some(item => item.state === "ready");
  $("stop").disabled = stopping;
  $("stop").textContent = stopping ? "Stopping…" : "Stop batch";
  $("convert").hidden = started && !running && !remaining && !failed;
  $("convert").disabled = !eligible.length || running;
  let action = filled ? "Convert " + eligible.length + (eligible.length === 1 ? " file" : " files") : "Convert files";
  if (started) action = running ? "Converting…" : (remaining ? "Resume batch" : "Retry failed files");
  $("convert").firstChild.textContent = action + " ";
  $("reset").hidden = !started || running;
  $("bundle").hidden = !completed.length || running;
  if (completed.length) {
    const single = completed.length === 1;
    $("bundle").href = resultUrl(single ? "download" : "archive", completed);
    $("bundle").lastChild.textContent = single ? "Download file" : "Download all (.zip)";
  }
}

async function convertItem(item) {
  item.state = "active";
  render();
  const params = new URLSearchParams({name:item.file.name, to:target});
  if (item.ext === "xlsx" && $("sheet").value) params.set("sheet", $("sheet").value);
  try {
    const response = await fetch("/convert?" + params, {method:"POST", body:item.file});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Conversion failed");
    item.result = result;
    item.state = "done";
  } catch (error) {
    item.error = error.message || "Conversion failed";
    item.state = "failed";
  }
  render();
}

$("stop").onclick = () => {
  stopping = true;
  render();
};
$("convert").onclick = async () => {
  started = running = true;
  stopping = false;
  const pending = queue.filter(item => item.ext !== target && !item.result);
  for (const item of pending) {
    item.state = "ready";
    item.error = "";
  }
  async function worker() {
    while (!stopping && pending.length) await convertItem(pending.shift());
  }
  await Promise.all([worker(), worker()]);
  running = false;
  render();
};
render();
