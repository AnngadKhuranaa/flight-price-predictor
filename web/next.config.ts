import type { NextConfig } from "next";

// Static export: `next build` writes a fully static site to web/out/.
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  trailingSlash: true,
  // Tailwind CSS v4 via its Turbopack loader. Without this rule globals.css is
  // passed through raw (@theme / @apply unprocessed, no utility classes).
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
      },
    },
  },
};

export default nextConfig;
