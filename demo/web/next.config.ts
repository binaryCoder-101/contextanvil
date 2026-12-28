import type { NextConfig } from "next";

const nextConfig: NextConfig = {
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
