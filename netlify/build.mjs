import { copyFile, mkdir, writeFile } from "node:fs/promises";

const apiUrl = process.env.KRILLION_API_URL;
if (!apiUrl) {
  throw new Error(
    "Set KRILLION_API_URL to the origin of the Python API service before deploying."
  );
}

let apiOrigin;
try {
  const parsedUrl = new URL(apiUrl);
  if (
    !["http:", "https:"].includes(parsedUrl.protocol) ||
    parsedUrl.pathname !== "/" ||
    parsedUrl.search ||
    parsedUrl.hash ||
    parsedUrl.username ||
    parsedUrl.password
  ) {
    throw new Error();
  }
  apiOrigin = parsedUrl.origin;
} catch {
  throw new Error("KRILLION_API_URL must be an HTTP(S) origin with no path.");
}

await mkdir("dist", { recursive: true });
await copyFile("index.html", "dist/index.html");
await writeFile(
  "dist/_redirects",
  `/api/* ${apiOrigin}/api/:splat 200!\n`,
  "utf8"
);
