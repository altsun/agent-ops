import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const files = {
  "api/dashboard.mjs": "./api/dashboard.mjs",
  "snapshot-site/entry.mjs": "./entry.mjs",
  "snapshot-site/read.mjs": "./read.mjs",
  "snapshot-site/vercel.mjs": "./vercel.mjs",
  "snapshot-site/snapshot.mjs": "./snapshot.mjs",
  "site/view.mjs": "../site/view.mjs",
  "history/archive.mjs": "../history/archive.mjs",
  "history/boundary.mjs": "../history/boundary.mjs",
  "history/read.mjs": "../history/read.mjs",
  "history/page.mjs": "../history/page.mjs",
  "site/window.mjs": "../site/window.mjs",
  "public/robots.txt": "../site/public/robots.txt",
  "vercel.json": "../site/vercel.json",
};

export function stage(target) {
  mkdirSync(target);
  for (const [path,source] of Object.entries(files)) {
    const destination=join(target,path);
    mkdirSync(dirname(destination),{recursive:true});
    copyFileSync(new URL(source,import.meta.url),destination);
  }
}
if (process.argv[2] !== undefined && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  stage(resolve(process.argv[2]));
}
