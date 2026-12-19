const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export const API_URL = API_BASE_URL;
export const WS_URL = API_BASE_URL.replace(/^http/, "ws");