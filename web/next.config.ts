import type { NextConfig } from "next";

// `output: "export"` turns the site into plain HTML/CSS/JS files in out/.
// No Node server is needed, so it can be hosted anywhere (we use Vercel).
// The trade-off: every page must be buildable ahead of time from the JSON
// files in public/data, which is exactly how TELLTALE is designed.
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
};

export default nextConfig;
