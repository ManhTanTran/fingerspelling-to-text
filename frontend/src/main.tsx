import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import LiveDemo from "./LiveDemo";
import "@fontsource/geist/400.css";
import "@fontsource/geist/500.css";
import "@fontsource/geist/700.css";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    {new URLSearchParams(window.location.search).get("demo") === "live" ? <LiveDemo /> : <App />}
  </React.StrictMode>,
);
