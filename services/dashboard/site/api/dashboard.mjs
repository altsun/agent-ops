// Receives requests only from the Vercel deployment. Vercel Authentication
// (All Deployments) must protect preview and production. This module has no
// access to the reporting API, user identity, credentials or runtime env.
import { fail, filter, html, render, synthetic } from "../view.mjs";

export function createHandler(clock = () => new Date()) {
  return request => {
    if (request.method !== "GET") return fail(405);
    try {
      const url = new URL(request.url);
      // A root rewrite may preserve the requested URL or supply the function URL.
      if (url.pathname !== "/" && url.pathname !== "/api/dashboard") return fail(404);
      const view = filter(url, clock());
      if (!view) return fail(400);
      return html(render(view, synthetic(view), "synthetic"));
    } catch {
      return fail(503);
    }
  };
}

export default { fetch: createHandler() };
