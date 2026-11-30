import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import openapiTS, { astToString } from "openapi-typescript";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const frontendRoot = path.resolve(__dirname, "..");
const backendRoot = path.resolve(frontendRoot, "..", "backend");
const outputPath = path.join(frontendRoot, "src", "types", "api.generated.ts");

const isCheckMode = process.argv.includes("--check");

async function loadOpenApiSchema() {
  const openApiUrl = process.env.OPENAPI_URL;
  if (openApiUrl) {
    const response = await fetch(openApiUrl);
    if (!response.ok) {
      throw new Error(`Failed to fetch OpenAPI schema from ${openApiUrl}: ${response.status}`);
    }
    return await response.json();
  }

  const rawJson = execFileSync(
    "uv",
    ["run", "python", "-c", "import json; from app.main import app; print(json.dumps(app.openapi()))"],
    {
      cwd: backendRoot,
      encoding: "utf-8",
      maxBuffer: 10 * 1024 * 1024,
    },
  );
  return JSON.parse(rawJson);
}

async function main() {
  const schema = await loadOpenApiSchema();
  const ast = await openapiTS(schema, { alphabetize: true });
  const header = [
    "// Auto-generated from FastAPI OpenAPI schema by scripts/generate-api-types.mjs.",
    "// Do not edit manually — run `npm run generate:types`.",
    "",
  ].join("\n");
  const generated = `${header}${astToString(ast)}`;

  if (isCheckMode) {
    if (!existsSync(outputPath)) {
      console.error(`Missing generated types file: ${outputPath}`);
      process.exit(1);
    }
    const existing = readFileSync(outputPath, "utf-8");
    if (existing !== generated) {
      console.error("OpenAPI TypeScript types are out of sync. Run `npm run generate:types`.");
      process.exit(1);
    }
    console.log("OpenAPI TypeScript types are in sync.");
    return;
  }

  mkdirSync(path.dirname(outputPath), { recursive: true });
  writeFileSync(outputPath, generated, "utf-8");
  console.log(`Generated ${path.relative(frontendRoot, outputPath)}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
