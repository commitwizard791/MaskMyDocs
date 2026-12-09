#!/usr/bin/env node
/**
 * Scan (and optionally redact) a document through the MaskMyDocs REST API.
 *
 * Requires Node 18+ for global fetch/FormData/Blob. No npm dependencies.
 *
 *   uvicorn maskmydocs.api.app:app --host 127.0.0.1 --port 8000
 *   node examples/js/scan.mjs ../sample_documents/sample_invoice.pdf
 *   node examples/js/scan.mjs invoice.pdf --redact --policy invoice_sharing --out clean.pdf
 *
 * Environment:
 *   MASKMYDOCS_URL      default http://127.0.0.1:8000
 *   MASKMYDOCS_API_KEY  sent as X-API-Key when set
 *
 * The API never returns original values; detections carry a masked preview only.
 */

import { readFile, writeFile } from "node:fs/promises";
import { basename } from "node:path";

const BASE = process.env.MASKMYDOCS_URL ?? "http://127.0.0.1:8000";
const API_KEY = process.env.MASKMYDOCS_API_KEY;

function parseArgs(argv) {
  const options = { redact: false, policy: null, entities: null, out: null, style: "black_box" };
  const positional = [];
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--redact") options.redact = true;
    else if (arg === "--policy") options.policy = argv[++i];
    else if (arg === "--entities") options.entities = argv[++i];
    else if (arg === "--style") options.style = argv[++i];
    else if (arg === "--out" || arg === "-o") options.out = argv[++i];
    else if (arg === "--help" || arg === "-h") options.help = true;
    else positional.push(arg);
  }
  options.file = positional[0];
  return options;
}

function headers(extra = {}) {
  return API_KEY ? { ...extra, "X-API-Key": API_KEY } : extra;
}

async function request(path, init) {
  const response = await fetch(`${BASE}${path}`, { ...init, headers: headers(init?.headers) });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      detail = (await response.json()).detail ?? detail;
    } catch {
      /* non-JSON error body */
    }
    throw new Error(`${response.status} ${detail}`);
  }
  return response;
}

function form(fileBytes, filename, fields) {
  const data = new FormData();
  data.set("file", new Blob([fileBytes]), filename);
  for (const [key, value] of Object.entries(fields)) {
    if (value !== null && value !== undefined && value !== "") data.set(key, String(value));
  }
  return data;
}

async function main() {
  const options = parseArgs(process.argv.slice(2));
  if (options.help || !options.file) {
    console.log(
      "usage: node scan.mjs FILE [--redact] [--policy NAME] [--entities a,b] [--style S] [--out FILE]",
    );
    return options.help ? 0 : 2;
  }

  const bytes = await readFile(options.file);
  const filename = basename(options.file);

  const health = await (await request("/health", { method: "GET" })).json();
  console.log(`server ${health.version} | OCR engines: ${health.ocr_engines.join(", ")}`);

  const scan = await (
    await request("/api/v1/scan", {
      method: "POST",
      body: form(bytes, filename, { entities: options.entities }),
    })
  ).json();

  console.log(`\n${scan.document.filename}: ${scan.document.page_count} page(s), text=${scan.text_source}`);
  console.log(`candidates: ${scan.detections.length}, review required: ${scan.review_required}`);
  console.log(`readiness: ${scan.privacy.readiness}`);
  if (scan.warnings.length) {
    for (const warning of scan.warnings) console.log(`  ! ${warning}`);
  }
  for (const detection of scan.detections) {
    console.log(
      `  p${detection.page} ${detection.entity_type.padEnd(14)} ${String(detection.masked_value).padEnd(18)} ` +
        `${detection.confidence.padEnd(6)} ${detection.method}`,
    );
  }

  if (!options.redact) return 0;

  const redaction = await (
    await request("/api/v1/redact", {
      method: "POST",
      body: form(bytes, filename, {
        entities: options.entities,
        policy: options.policy,
        style: options.style,
      }),
    })
  ).json();

  console.log(`\nredacted: ${redaction.entities_redacted}`);
  console.log(`verification: ${redaction.verification?.status ?? "n/a"}`);
  for (const check of redaction.verification?.checks ?? []) {
    console.log(`  [${check.status}] ${check.name}: ${check.detail}`);
  }

  if (!redaction.download_url) {
    console.log("no download token returned");
    return 1;
  }

  const download = await request(redaction.download_url, { method: "GET" });
  const output = options.out ?? filename.replace(/(\.[^.]+)$/, "_redacted$1");
  await writeFile(output, Buffer.from(await download.arrayBuffer()));
  console.log(`saved: ${output} (download tokens are single-use)`);

  if (redaction.passport) {
    const passportPath = output.replace(/(\.[^.]+)$/, ".passport.json");
    await writeFile(passportPath, JSON.stringify(redaction.passport, null, 2));
    console.log(`passport: ${passportPath}`);
  }
  return 0;
}

main().then(
  (code) => process.exit(code),
  (error) => {
    console.error(`error: ${error.message}`);
    process.exit(1);
  },
);
