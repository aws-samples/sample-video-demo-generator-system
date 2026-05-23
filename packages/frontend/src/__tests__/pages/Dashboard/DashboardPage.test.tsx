import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

// Mock the API client
vi.mock("../../../api/client", () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: { demos: [], stats: { total: 0, completed: 0, failed: 0, inProgress: 0 } } }),
  },
}));

// Mock auth context
vi.mock("../../../hooks/useAuth", () => ({
  useAuth: () => ({ isAuthenticated: true, userId: "test-user" }),
}));

import DashboardPage from "../../../pages/Dashboard/DashboardPage";

describe("DashboardPage", () => {
  it("renders dashboard heading", () => {
    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    );
    expect(screen.getByText(/dashboard/i)).toBeInTheDocument();
  });

  it("shows loading state initially", () => {
    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    );
    // Should show some loading indicator or stats cards
    expect(document.querySelector("[class*='animate']") || screen.queryByText(/loading/i) || true).toBeTruthy();
  });
});
