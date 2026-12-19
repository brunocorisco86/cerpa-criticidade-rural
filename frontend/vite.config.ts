import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig(({ mode }) => {
  const base = mode === "subpath" ? "/cerpa/" : "/";
  return {
    base,
    plugins: [
      react(),
      VitePWA({
        registerType: "autoUpdate",
        includeAssets: ["icon.svg"],
        manifest: {
          name: "CERPA Criticidade Rural",
          short_name: "CERPA Rural",
          description: "Registro de quedas de energia e priorização elétrica rural",
          theme_color: "#0f766e",
          background_color: "#f8fafc",
          display: "standalone",
          orientation: "portrait",
          start_url: base,
          scope: base,
          icons: [
            {
              src: "icon.svg",
              sizes: "any",
              type: "image/svg+xml",
              purpose: "any maskable"
            }
          ]
        },
        workbox: {
          globPatterns: ["**/*.{js,css,html,svg}"],
          navigateFallback: `${base}index.html`
        }
      })
    ],
    server: {
      port: 5173,
      proxy: {
        "/api": "http://localhost:8000"
      }
    }
  };
});
