import js from "@eslint/js";
import tseslint from "typescript-eslint";
export default [
  {
    ignores: ["dist", "**/*.generated.ts", "test-results", "playwright-report"],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
];
