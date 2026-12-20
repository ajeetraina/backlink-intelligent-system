#!/usr/bin/env node
// Copies engine snapshots into the static site.
//   ../data/public   -> public/data
//   ../reports       -> public/reports
//   ../data/private  -> public/data/private   (only when INCLUDE_PRIVATE=1)
// Missing source directories are tolerated. If ../data/public does not exist,
// any existing public/data (e.g. a local fixture) is left untouched.
import { cpSync, existsSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..");
const repo = resolve(root, "..");

function copyDir(src, dest, label) {
  if (!existsSync(src)) {
    console.log(`[sync-data] skip ${label}: ${src} not found`);
    return false;
  }
  rmSync(dest, { recursive: true, force: true });
  mkdirSync(dest, { recursive: true });
  cpSync(src, dest, { recursive: true, filter: (p) => !p.endsWith(".gitkeep") });
  console.log(`[sync-data] ${label}: ${src} -> ${dest}`);
  return true;
}

const publicData = join(root, "public", "data");
const hasPublic =
  existsSync(join(repo, "data", "public", "live")) || existsSync(join(repo, "data", "public", "demo"));
if (hasPublic) {
  copyDir(join(repo, "data", "public"), publicData, "public snapshots");
} else {
  console.log("[sync-data] no ../data/public snapshots; keeping existing public/data");
}
copyDir(join(repo, "reports"), join(root, "public", "reports"), "reports");

if (process.env.INCLUDE_PRIVATE === "1") {
  copyDir(join(repo, "data", "private"), join(publicData, "private"), "private snapshots (auth-protected)");
} else {
  rmSync(join(publicData, "private"), { recursive: true, force: true });
}
