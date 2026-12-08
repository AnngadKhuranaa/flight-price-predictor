import type { NextConfig } from "next";

// Static export: `next build` writes a fully static site to web/out/.
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  trailingSlash: true,
};

export default nextConfig;
