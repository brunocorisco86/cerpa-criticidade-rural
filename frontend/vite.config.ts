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
          id: base,
          lang: "pt-BR",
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
              src: `${base}icon.svg`,
              sizes: "any",
              type: "image/svg+xml",
              purpose: "any maskable"
            }
          ]
        },
        workbox: {
          globPatterns: ["**/*.{js,css,html,svg}"],
          cleanupOutdatedCaches: true,
          clientsClaim: true,
          skipWaiting: true,
          navigateFallback: `${base}index.html`,
          // Never hijack API, health, metrics or docs navigations with the SPA shell.
          navigateFallbackDenylist: [
            /^\/cerpa\/api\//,
            /^\/api\//,
            /^\/cerpa\/health/,
            /^\/health/,
            /^\/cerpa\/metrics/,
            /^\/metrics/,
            /^\/cerpa\/docs/,
            /^\/cerpa\/redoc/,
            /^\/cerpa\/openapi\.json/
          ],
          // Never cache authenticated API responses or personal data.
          runtimeCaching: [
            {
              urlPattern: ({ url }) =>
                url.pathname.startsWith("/cerpa/api/") || url.pathname.startsWith("/api/"),
              handler: "NetworkOnly"
            }
          ]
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
