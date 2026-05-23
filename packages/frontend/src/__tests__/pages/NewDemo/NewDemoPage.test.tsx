import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

vi.mock("../../../api/client", () => ({
  default: { post: vi.fn().mockResolvedValue({ data: { demoId: "d-1" } }) },
}));

vi.mock("../../../hooks/useAuth", () => ({
  useAuth: () => ({ isAuthenticated: true, userId: "test-user" }),
}));

import NewDemoPage from "../../../pages/NewDemo/NewDemoPage";

describe("NewDemoPage", () => {
  it("renders the first step (description)", () => {
    render(
      <MemoryRouter>
        <NewDemoPage />
      </MemoryRouter>
    );
    expect(screen.getByText(/new demo/i) || screen.getByText(/description/i)).toBeTruthy();
  });

  it("has a next/continue button", () => {
    render(
      <MemoryRouter>
        <NewDemoPage />
      </MemoryRouter>
    );
    const btn = screen.queryByRole("button", { name: /next|continue/i });
    expect(btn).toBeTruthy();
  });
});
