import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const files = {
  "api/dashboard.mjs": "./api/dashboard.mjs",
  "vercel.json": "../site/vercel.json",
  "public/robots.txt": "../site/public/robots.txt",
  "runtime/api/src/validation/dashboard-response.cjs": "../../api/src/validation/dashboard-response.cjs",
  "runtime/dashboard/report-client.mjs": "../report-client.mjs",
  "runtime/dashboard/report-policy.mjs": "../report-policy.mjs",
  "runtime/dashboard/site/view.mjs": "../site/view.mjs",
  "runtime/dashboard/site/window.mjs": "../site/window.mjs",
};

// Never include .env, repository metadata, Worker or other source files. Use a
// deliberately new target directory, refusing to mix output and existing files.
export function stage(target) {
  mkdirSync(target);
  for (const [dest,source] of Object.entries(files)) {
    const output = join(target,dest);
    mkdirSync(dirname(output),{recursive:true});
    copyFileSync(new URL(source,import.meta.url),output);
  }
}
if (process.argv[2] !== undefined && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  stage(resolve(process.argv[2]));
}
