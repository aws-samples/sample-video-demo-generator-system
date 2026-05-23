import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import StatusBadge from "../../components/StatusBadge";
import type { DemoStatus } from "../../types";

describe("StatusBadge", () => {
  it("renders SUBMITTED status", () => {
    render(<StatusBadge status="SUBMITTED" />);
    expect(screen.getByText("Submitted")).toBeInTheDocument();
  });

  it("renders COMPLETED status with green styling", () => {
    render(<StatusBadge status="COMPLETED" />);
    const badge = screen.getByText("Completed");
    expect(badge).toBeInTheDocument();
    expect(badge.className).toContain("bg-green");
  });

  it("renders FAILED status with red styling", () => {
    render(<StatusBadge status="FAILED" />);
    const badge = screen.getByText("Failed");
    expect(badge).toBeInTheDocument();
    expect(badge.className).toContain("bg-red");
  });

  it("renders all known statuses without error", () => {
    const statuses: DemoStatus[] = [
      "SUBMITTED", "ANALYZING", "GENERATING_SCRIPT", "AWAITING_CONFIRMATION",
      "EXECUTING", "RECORDING", "GENERATING_NARRATION", "UPLOADING",
      "COMPLETED", "FAILED", "CANCELLED",
    ];
    statuses.forEach((status) => {
      const { unmount } = render(<StatusBadge status={status} />);
      unmount();
    });
  });
});
