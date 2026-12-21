import { CssBaseline } from "@mui/material";
import {
  createTheme,
  ThemeProvider,
  responsiveFontSizes,
} from "@mui/material/styles";
import App from "App";
import React from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { theme } from "constants/theme";
import { ScrollToTop } from "Components";

import "@fontsource/roboto-serif/400.css";
import "@fontsource/roboto/300.css";
import "@fontsource/roboto/400.css";
import "@fontsource/roboto/500.css";
import "@fontsource/roboto/700.css";
import "@fontsource/kanit/500.css";
import "@fontsource/kanit/700.css";

import * as serviceWorker from "./serviceWorker";

// ASReview LAB often runs on localhost without a network connection. Like
// react-query v3, always make the first request and only pause retries while
// the browser is offline (TanStack Query skips requests when offline by default).
const queryClient = new QueryClient({
  defaultOptions: {
    queries: { networkMode: "offlineFirst" },
    mutations: { networkMode: "offlineFirst" },
  },
});

function ASReviewApp() {
  let muiTheme = createTheme({
    // cssVariables: true,
    ...theme,
  });
  muiTheme = responsiveFontSizes(muiTheme);

  return (
    <React.StrictMode>
      <CssBaseline />
      <ThemeProvider theme={muiTheme}>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <ScrollToTop />
            <App />
          </BrowserRouter>
        </QueryClientProvider>
      </ThemeProvider>
    </React.StrictMode>
  );
}

const container = document.getElementById("root");
const root = createRoot(container);
root.render(<ASReviewApp />);

// Register the service worker for offline support
serviceWorker.register();
