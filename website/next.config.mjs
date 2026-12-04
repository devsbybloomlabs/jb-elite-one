/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "export", // fully static; deploy the out/ folder to any host
  images: { unoptimized: true },
  trailingSlash: false,
};

export default nextConfig;
