import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV === "development";

const nextConfig: NextConfig = {
  // Prevent Next.js from stripping trailing slashes on proxied Django API calls
  skipTrailingSlashRedirect: true,
  // In local dev, proxy /api/* to the Django server on :8000.
  // On Vercel, vercel.json routes /api/* directly to the Django service.
  async rewrites() {
    if (!isDev) return [];
    return [
      {
        source: "/api/:path*",
        destination: "http://127.0.0.1:8000/api/:path*",
      },
    ];
  },
};

export default nextConfig;
