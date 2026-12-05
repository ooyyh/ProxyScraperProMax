/**
 * ProxyScraper ProMax — external cron dispatcher (Cloudflare Worker).
 *
 * GitHub's built-in scheduler never fires for this account (verified across
 * several repositories: zero `schedule` runs while push/dispatch work). This
 * Worker triggers the update workflow on a cron trigger instead.
 *
 * Deploy:
 *   cd worker
 *   npx wrangler deploy --config wrangler-cron.toml
 *   npx wrangler secret put GITHUB_TOKEN --config wrangler-cron.toml
 *
 * GITHUB_TOKEN needs: fine-grained PAT scoped to this repository with
 *   - Actions: Read and write
 *   - Contents: Read
 */

export default {
  async scheduled(controller, env, ctx) {
    const repo = env.GITHUB_REPO || "ooyyh/ProxyScraperProMax";
    const workflow = env.GITHUB_WORKFLOW || "pool-update.yml";
    const ref = env.GITHUB_REF || "main";
    const token = env.GITHUB_TOKEN;

    if (!token) {
      console.error("GITHUB_TOKEN is not set");
      return;
    }

    const url = `https://api.github.com/repos/${repo}/actions/workflows/${workflow}/dispatches`;
    const response = await fetch(url, {
      method: "POST",
      headers: {
        authorization: `Bearer ${token}`,
        accept: "application/vnd.github+json",
        "user-agent": "pspm-cron",
        "content-type": "application/json"
      },
      body: JSON.stringify({
        ref,
        inputs: {
          max_candidates: env.MAX_CANDIDATES || "20000",
          max_alive: env.MAX_ALIVE || "5000",
          max_geo: env.MAX_GEO || "6000",
          provider_sample: env.PROVIDER_SAMPLE || "150"
        }
      })
    });

    console.log(`dispatch ${repo}/${workflow}@${ref} -> ${response.status}`);
    if (!response.ok) {
      console.error(await response.text());
    }
  },

  async fetch(request, env) {
    // Manual trigger: GET /?token=...  (optional convenience endpoint)
    const url = new URL(request.url);
    const token = url.searchParams.get("token");
    if (token && env.GITHUB_TOKEN && token === env.TRIGGER_SECRET) {
      await this.scheduled(null, env, null);
      return new Response("dispatched\n", { headers: { "content-type": "text/plain" } });
    }
    return new Response(
      "ProxyScraper ProMax cron dispatcher.\nTriggers the update workflow on a schedule.\n",
      { headers: { "content-type": "text/plain" } }
    );
  }
};
