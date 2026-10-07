"use client";

import { useAuth } from "@clerk/nextjs";
import { useCallback } from "react";

import { createApiClient, type ApiClient } from "./api";

/**
 * API client for client components. Returns a getter rather than a client so
 * every call fetches a fresh token; Clerk rotates short-lived session tokens
 * and a cached one would start failing mid-session.
 */
export function useApi(): () => Promise<ApiClient> {
  const { getToken } = useAuth();

  return useCallback(async () => createApiClient(await getToken()), [getToken]);
}
