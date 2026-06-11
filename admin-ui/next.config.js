/** @type {import('next').NextConfig} */
module.exports = {
  async rewrites() {
    return [
      {
        source: "/api/sentinel/:path*",
        destination: `${process.env.SENTINEL_URL || "http://localhost:8000"}/:path*`,
      },
    ];
  },
};
