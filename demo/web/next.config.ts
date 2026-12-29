import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The browser tests build the site twice, without and with a server (see package.json).
  distDir: process.env.NEXT_DIST_DIR || ".next",
  // `next dev` would write notes for coding agents (AGENTS.md) into this folder.
  agentRules: false,
  experimental: { agentUpgrade: false },
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
};

export default nextConfig;
