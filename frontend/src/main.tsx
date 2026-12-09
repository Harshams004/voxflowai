import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { LanguagesProvider } from "./lib/languages";
import { SettingsProvider } from "./lib/settings";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <SettingsProvider>
        <LanguagesProvider>
          <App />
        </LanguagesProvider>
      </SettingsProvider>
    </BrowserRouter>
  </StrictMode>,
);
