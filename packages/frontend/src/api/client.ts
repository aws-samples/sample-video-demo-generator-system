import axios, { AxiosError } from "axios";
import type { ApiError } from "../types";

const api = axios.create({
  baseURL: "/api",
  timeout: 30000,
  headers: { "Content-Type": "application/json" },
});

// Request interceptor — attach API key
api.interceptors.request.use((config) => {
  const apiKey = localStorage.getItem("apiKey");
  if (apiKey) {
    config.headers["x-api-key"] = apiKey;
  }
  return config;
});

// Response interceptor — normalize errors
api.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiError>) => {
    if (error.response?.status === 401) {
      localStorage.removeItem("apiKey");
      window.location.href = "/login";
    }
    const apiError: ApiError = error.response?.data ?? {
      code: "NETWORK_ERROR",
      message: error.message || "Network error",
      retryable: true,
    };
    return Promise.reject(apiError);
  },
);

/** Flush the analysis cache for a specific URL. */
export async function flushAnalysisCache(url: string): Promise<{ deleted: boolean; message: string }> {
  const resp = await api.delete("/analysis/cache", { params: { url } });
  return resp.data;
}

export default api;
