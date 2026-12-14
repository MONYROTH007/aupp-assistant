import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // The backend only allows this origin (CORS_ORIGINS), so keep the port fixed.
  server: { port: 5173, strictPort: true },
});
