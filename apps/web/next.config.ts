import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  // react-pdf / pdfjs optional native canvas dependency is unused in the browser.
  webpack: (config) => {
    config.resolve.alias = {
      ...config.resolve.alias,
      canvas: false,
    };
    return config;
  },
};

export default nextConfig;
