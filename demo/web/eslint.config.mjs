import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";
import prettier from "eslint-config-prettier/flat";

export default defineConfig([
  ...nextVitals,
  ...nextTs, // includes the rule against `any`
  prettier,
  globalIgnores([
    ".next/**",
    ".next-server/**",
    "next-env.d.ts",
    "public/data/**",
    "lib/api-types.ts",
  ]),
]);
