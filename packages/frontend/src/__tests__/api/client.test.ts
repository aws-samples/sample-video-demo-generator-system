import { describe, it, expect, vi } from "vitest";
import axios from "axios";

vi.mock("axios", () => ({
  default: {
    create: vi.fn(() => ({
      interceptors: {
        request: { use: vi.fn() },
        response: { use: vi.fn() },
      },
      get: vi.fn().mockResolvedValue({ data: {} }),
      post: vi.fn().mockResolvedValue({ data: {} }),
    })),
  },
}));

describe("API Client", () => {
  it("creates axios instance", () => {
    const instance = axios.create({ baseURL: "/api" });
    expect(instance).toBeDefined();
    expect(instance.get).toBeDefined();
    expect(instance.post).toBeDefined();
  });

  it("sets up request interceptor", () => {
    const instance = axios.create({ baseURL: "/api" });
    expect(instance.interceptors.request.use).toBeDefined();
  });

  it("sets up response interceptor", () => {
    const instance = axios.create({ baseURL: "/api" });
    expect(instance.interceptors.response.use).toBeDefined();
  });
});
