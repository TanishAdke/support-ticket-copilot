import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import App from "./App";

describe("App foundation", () => {
  it("renders title and M0 milestone status", () => {
    render(<App />);
    expect(screen.getByRole("heading", { name: /Support-Ticket AI Copilot/i })).toBeInTheDocument();
    expect(screen.getByText(/M0 Foundation/i)).toBeInTheDocument();
    expect(screen.getByText("Done")).toBeInTheDocument();
  });
});
