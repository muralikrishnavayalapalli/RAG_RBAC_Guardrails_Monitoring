const headers = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "same-origin" },
];

/** @type {import('next').NextConfig} */
module.exports = {
  poweredByHeader: false,
  output: process.env.BUILD_STANDALONE === "true" ? "standalone" : undefined, // for frontend/Dockerfile
  headers: async () => [{ source: "/:path*", headers }],
};
