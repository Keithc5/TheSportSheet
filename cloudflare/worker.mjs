// Independent scheduler for the existing single-writer collector.
const API = "https://api.github.com/repos/Keithc5/TheSportSheet/actions/workflows/darts-results.yml";
const ACTIVE = ["queued", "in_progress", "pending", "requested", "waiting"];
const MIN_GAP_MS = 5 * 60 * 1000;

export async function check(env, now = Date.now(), request = fetch) {
  if (!env.GITHUB_TOKEN) throw new Error("Missing GITHUB_TOKEN secret");
  const headers = {
    Authorization: "Bearer " + env.GITHUB_TOKEN,
    Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "TheSportSheet-scheduler",
  };
  async function runs(status) {
    const query = new URLSearchParams({branch:"main", per_page:"1"});
    if (status) query.set("status", status);
    const response = await request(API + "/runs?" + query, {headers});
    if (!response.ok) throw new Error("GitHub runs check failed: HTTP " + response.status);
    const data = await response.json();
    if (!Array.isArray(data.workflow_runs)) throw new Error("Invalid workflow run response");
    return data.workflow_runs;
  }
  // Check all active states explicitly, not just the latest run. Fail closed
  // if any check is unavailable. GitHub's existing concurrency lock is the
  // final single-writer guard if a push/schedule races with this dispatch.
  const [recent, ...active] = await Promise.all([runs(), ...ACTIVE.map(runs)]);
  if (active.some(rows => rows.length) || recent.some(run => run.status !== "completed")) {
    return {action:"skip", reason:"collector-active"};
  }
  if (recent.length) {
    const stamps = [recent[0].created_at, recent[0].run_started_at]
      .filter(Boolean).map(Date.parse).filter(Number.isFinite);
    if (!stamps.length) throw new Error("Missing workflow timestamp");
    if (now - Math.max(...stamps) < MIN_GAP_MS) return {action:"skip",reason:"recent-run"};
  }
  if (env.ENABLE_DISPATCH !== "true") return {action:"dry-run",reason:"collector-due"};
  // No automatic retries after POST: an ambiguous response could mean GitHub
  // accepted the run. The next scheduled check re-reads the queue first.
  const response = await request(API + "/dispatches", {
    method:"POST", headers:{...headers,"Content-Type":"application/json"},
    body:JSON.stringify({ref:"main",inputs:{full:"false"}})
  });
  if (!response.ok) throw new Error("GitHub dispatch failed: HTTP " + response.status);
  return {action:"dispatched",reason:"collector-due",http:response.status};
}

export default {
  async scheduled(controller, env) {
    try {
      const result = await check(env);
      console.log(JSON.stringify({scheduledAt:new Date(controller.scheduledTime).toISOString(),...result}));
    } catch (error) {
      // Only known sanitized errors or a generic failure; never dump request headers.
      const message = String(error?.message || "");
      const safe = /^(Missing GITHUB_TOKEN secret|GitHub (runs check|dispatch) failed: HTTP \d{3}|Invalid workflow run response|Missing workflow timestamp)$/.test(message) ? message : "Scheduler request failed";
      console.error(JSON.stringify({action:"error",reason:safe}));
      throw new Error(safe);
    }
  },
  async fetch() {
    // Public read-only status, never a dispatch URL.
    return new Response("The Sport Sheet scheduler is deployed. See scheduled execution logs for health.", {headers:{"Content-Type":"text/plain; charset=utf-8","Cache-Control":"no-store"}});
  }
};
