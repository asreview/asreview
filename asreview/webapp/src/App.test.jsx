import { createTheme, ThemeProvider } from "@mui/material/styles";
import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import App from "App";
import { theme } from "constants/theme";

// Signed out: the app asks the API for the current user on load.
vi.mock("api", async (importOriginal) => {
  const api = await importOriginal();
  return {
    ...api,
    AuthAPI: {
      ...api.AuthAPI,
      user: () => Promise.reject(new Error("Not signed in")),
    },
  };
});

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let container;
let root;

beforeEach(() => {
  // Set by Flask in index.html.
  window.authentication = true;
  window.allowAccountCreation = true;
  window.emailVerification = false;
  window.oAuthData = false;
  window.loginNotice = false;
  window.loginInfo = "Welcome to **ASReview LAB**";

  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
});

it("renders the sign-in page", async () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  await act(async () => {
    root.render(
      <ThemeProvider theme={createTheme(theme)}>
        <QueryClientProvider client={queryClient}>
          <MemoryRouter initialEntries={["/signin"]}>
            <App />
          </MemoryRouter>
        </QueryClientProvider>
      </ThemeProvider>,
    );
  });

  expect(container.querySelector("input[type=password]")).not.toBeNull();
  expect(container.textContent).toContain("Sign in");
  // window.loginInfo is rendered as markdown.
  expect(container.querySelector("strong")?.textContent).toBe("ASReview LAB");
});
