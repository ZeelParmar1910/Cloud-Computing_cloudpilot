// The upload page. It only talks to the API described in PROTOCOL.md.

const API = ""; // empty: the API runs at the same address as this page
const LARGEST_FILE = 50 * 1024 * 1024;
const CHECK_EVERY = 1500; // milliseconds

const TASKS = {
  photo_resize: { name: "Resize photo", files: "photos", kind: "image/" },
  invoice_ocr: { name: "Read invoice", files: "invoice images", kind: "image/" },
  video_compress: { name: "Compress video", files: "videos", kind: "video/" },
};
const PLANS = { high: "Express", medium: "Standard", low: "Bulk" };
// How each status from PROTOCOL.md looks to the shop: text and finished steps.
const STATUSES = {
  UPLOADING: ["Uploading", 0],
  QUEUED: ["Waiting", 1],
  DISPATCHED: ["Up next", 1],
  RUNNING: ["Processing", 2],
  COMPLETED: ["Ready", 3],
  FAILED: ["Could not be processed", 3],
};

const find = (id) => document.getElementById(id);
const form = find("send-form");
let chosen = [];
let jobs = loadJobs();

// The list survives a page reload, because it is saved in this browser.
function loadJobs() {
  try {
    const saved = JSON.parse(localStorage.getItem("cloudpilot-jobs")) ?? [];
    return saved.filter((job) => job.status !== "UPLOADING");
  } catch {
    return [];
  }
}

function saveJobs() {
  try {
    localStorage.setItem("cloudpilot-jobs", JSON.stringify(jobs));
  } catch {
    // Private browsing can block this. The page still works without it.
  }
}

const isFinished = (job) => job.status === "COMPLETED" || job.status === "FAILED";
const plural = (number, word) => `${number} ${word}${number === 1 ? "" : "s"}`;

// ---- Choosing files

function showTask() {
  const task = TASKS[form.job_type.value];
  find("drop-title").textContent = `Choose ${task.files}`;
  find("files").accept = `${task.kind}*`;
  chooseFiles([]);
}

function chooseFiles(files) {
  const { kind, files: wanted } = TASKS[form.job_type.value];
  const good = files.filter((file) => file.type.startsWith(kind) && file.size > 0
    && file.size <= LARGEST_FILE);
  const skipped = files.length - good.length;
  chosen = good;
  find("message").textContent = skipped
    ? `${plural(skipped, "file")} skipped. Use ${wanted} of up to 50 MB.`
    : "";
  find("chosen").textContent = good.length > 3
    ? `${good.length} files chosen`
    : good.map((file) => file.name).join(", ");
  find("send").disabled = good.length === 0;
  find("send").textContent = good.length ? `Send ${plural(good.length, "file")}` : "Send files";
}

form.addEventListener("change", (event) => {
  if (event.target.name === "job_type") showTask();
  if (event.target.id === "files") {
    chooseFiles([...event.target.files]);
    event.target.value = ""; // so the same file can be chosen again
  }
});

const drop = find("drop");
for (const name of ["dragover", "dragleave", "drop"]) {
  drop.addEventListener(name, (event) => {
    event.preventDefault();
    drop.classList.toggle("over", name === "dragover");
    if (name === "drop") chooseFiles([...event.dataTransfer.files]);
  });
}

// ---- Talking to the API

async function request(path, options) {
  const response = await fetch(API + path, options);
  if (!response.ok) throw new Error(`The server answered ${response.status}`);
  return response;
}

async function sendFile(file, job_type, priority) {
  const job = { name: file.name, job_type, priority, status: "UPLOADING" };
  jobs.unshift(job);
  showJobs();
  try {
    // 1. Ask for a job ID and an upload link. 2. Upload. 3. Confirm.
    const answer = await request("/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename: file.name, job_type, priority }),
    });
    const { job_id, upload_url } = await answer.json();
    await request(upload_url, { method: "PUT", body: file });
    await request(`/jobs/${job_id}/confirm`, { method: "POST" });
    job.job_id = job_id;
    job.status = "QUEUED";
    return true;
  } catch {
    jobs.splice(jobs.indexOf(job), 1);
    return false;
  } finally {
    saveJobs();
    showJobs();
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const files = chosen;
  const { job_type, priority } = Object.fromEntries(new FormData(form));
  chooseFiles([]);
  const failed = [];
  for (const file of files) {
    if (!(await sendFile(file, job_type, priority))) failed.push(file);
  }
  if (failed.length) {
    chooseFiles(failed);
    find("message").textContent =
      `${plural(failed.length, "file")} not sent. Check the connection and send again.`;
  }
});

async function checkJobs() {
  const open = jobs.filter((job) => job.job_id && !isFinished(job));
  await Promise.all(open.map(async (job) => {
    try {
      const answer = await request(`/jobs/${job.job_id}`);
      const { status, download_url } = await answer.json();
      Object.assign(job, { status, download_url });
    } catch {
      // Try again at the next check.
    }
  }));
  if (open.length) {
    saveJobs();
    showJobs();
  }
  setTimeout(checkJobs, CHECK_EVERY);
}

// ---- Showing the list

function showJob(job) {
  const item = find("job-template").content.firstElementChild.cloneNode(true);
  const [text, step] = STATUSES[job.status] ?? [job.status, 1];
  item.classList.add(job.priority, `step-${step}`);
  item.classList.toggle("failed", job.status === "FAILED");
  const fill = (name, value) => { item.querySelector(name).textContent = value; };
  fill(".plan", PLANS[job.priority]);
  fill(".name", job.name); // textContent, so a file name can never run as code
  fill(".task", TASKS[job.job_type].name);
  fill(".status", text);
  item.querySelector(".name").title = job.name;
  if (job.status === "COMPLETED" && job.download_url) {
    const link = item.querySelector(".download");
    link.href = API + job.download_url;
    link.setAttribute("aria-label", `Download ${job.name}`);
    link.hidden = false;
  }
  return item;
}

function showJobs() {
  const ready = jobs.filter((job) => job.status === "COMPLETED").length;
  find("jobs").replaceChildren(...jobs.map(showJob));
  find("empty").hidden = jobs.length > 0;
  find("clear").hidden = !jobs.some(isFinished);
  const summary = jobs.length ? `${ready} of ${jobs.length} ready` : "";
  if (find("summary").textContent !== summary) find("summary").textContent = summary;
}

find("clear").addEventListener("click", () => {
  jobs = jobs.filter((job) => !isFinished(job));
  saveJobs();
  showJobs();
});

showTask();
showJobs();
checkJobs();
