import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import App from "./App.jsx";
import { AUTH_MODE } from "./auth.js";
import "./styles.css";

// The Cognito screens are loaded only when they are needed.
const CognitoGate = lazy(() => import("./CognitoGate.jsx"));

const app = (
  <BrowserRouter>
    <App />
  </BrowserRouter>
);

createRoot(document.getElementById("root")).render(
  <StrictMode>
    {AUTH_MODE === "cognito" ? (
      <Suspense fallback={<p className="page">Loading…</p>}>
        <CognitoGate>{app}</CognitoGate>
      </Suspense>
    ) : (
      app
    )}
  </StrictMode>,
);
