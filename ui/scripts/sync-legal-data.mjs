import { cp, mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const uiRoot = path.resolve(here, "..");
const repoRoot = path.resolve(uiRoot, "..");
const reportRoot = path.join(repoRoot, "reports", "legal-pipeline");
const outputRoot = path.join(uiRoot, "public", "legal-pipeline");
const sourceRoot = path.join(outputRoot, "sources");
const reportFiles = [
  "summary.json",
  "classifications.json",
  "applications.json",
  "agent-trace.json",
  "segmentation-trace.json",
  "action-chunks.json",
  "content-rewrite-trace.json",
  "issues.json",
  "documents.json",
  "version-store.json",
];

await mkdir(sourceRoot, { recursive: true });
await Promise.all(
  reportFiles.map((name) =>
    cp(path.join(reportRoot, name), path.join(outputRoot, name)),
  ),
);

const classifications = JSON.parse(
  await readFile(path.join(reportRoot, "classifications.json"), "utf8"),
);
const sourceIndex = {};
for (const item of classifications) {
  const sourcePath = path.resolve(item.path);
  const fileName = path.basename(sourcePath);
  await cp(sourcePath, path.join(sourceRoot, fileName));
  sourceIndex[item.document_code] = `/legal-pipeline/sources/${encodeURIComponent(fileName)}`;
}
await writeFile(
  path.join(outputRoot, "source-index.json"),
  `${JSON.stringify(sourceIndex, null, 2)}\n`,
  "utf8",
);

console.log(
  `Synced ${reportFiles.length} reports and ${classifications.length} legal sources.`,
);
