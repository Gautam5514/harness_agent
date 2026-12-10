import path from "node:path";

import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // this folder is the app root (the repo also holds backend/ and the personal agent)
  outputFileTracingRoot: path.join(__dirname),
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
