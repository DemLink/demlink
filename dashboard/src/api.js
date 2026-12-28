import { getAuthHeaders } from "./auth.js";

const BASE_URL = (import.meta.env?.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

/** An error answer of the API, with the text for the user and the machine code. */
export class ApiError extends Error {
  constructor(message, code, status) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

/**
 * Call the staff API and return the JSON answer.
 * Options: method, body (an object) and signal (to stop the call).
 */
export async function api(path, { method = "GET", body, signal } = {}) {
  if (BASE_URL === "mock") {
    const { mockApi } = await import("./mocks/index.js");
    return mockApi(path, { method, body });
  }

  const headers = await getAuthHeaders();
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch(BASE_URL + path, {
      method,
      headers,
      signal,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError("The DemLink API cannot be reached.", "NETWORK", 0);
  }
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  if (response.status === 401) {
    throw new ApiError("Please sign in again.", "UNAUTHENTICATED", 401);
  }
  throw new ApiError(
    data?.detail || `The request failed (${response.status}).`,
    data?.code || "UNKNOWN",
    response.status,
  );
}

export const post = (path, body = {}) => api(path, { method: "POST", body });
