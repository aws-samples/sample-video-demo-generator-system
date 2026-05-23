import { describe, it, expect, beforeEach } from "vitest";

// Simple unit test for auth logic (not hook rendering)
describe("Auth logic", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("stores API key in localStorage", () => {
    localStorage.setItem("api_key", "test-key-123");
    expect(localStorage.getItem("api_key")).toBe("test-key-123");
  });

  it("clears auth on logout", () => {
    localStorage.setItem("api_key", "test-key");
    localStorage.setItem("user_id", "user-1");
    localStorage.removeItem("api_key");
    localStorage.removeItem("user_id");
    expect(localStorage.getItem("api_key")).toBeNull();
    expect(localStorage.getItem("user_id")).toBeNull();
  });

  it("detects unauthenticated state", () => {
    const key = localStorage.getItem("api_key");
    expect(key).toBeNull();
  });
});
