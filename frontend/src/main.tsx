import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./index.css";

const umamiWebsiteId = import.meta.env.VITE_UMAMI_WEBSITE_ID?.trim();
if (import.meta.env.PROD && umamiWebsiteId) {
  const existing = document.querySelector(
    `script[data-website-id="${umamiWebsiteId}"]`
  );
  if (!existing) {
    const script = document.createElement("script");
    script.defer = true;
    script.src =
      import.meta.env.VITE_UMAMI_SCRIPT_URL?.trim() ||
      "https://cloud.umami.is/script.js";
    script.dataset.websiteId = umamiWebsiteId;
    document.head.appendChild(script);
  }
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
