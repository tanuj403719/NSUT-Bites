import { apiClient } from "@/services/apiClient";
import type { LoginRequest, RegisterRequest, TokenResponse, UserResponse } from "@/types/api";

// POST /auth/login: exchanges e-mail + password for an NSUT Bites JWT.
export async function login(body: LoginRequest): Promise<TokenResponse> {
  return (await apiClient.post<TokenResponse>("/auth/login", body)).data;
}

// POST /auth/register: creates a student account on the configured campus (campus is NOT verified).
export async function register(body: RegisterRequest): Promise<UserResponse> {
  return (await apiClient.post<UserResponse>("/auth/register", body)).data;
}

// GET /users/me: the logged-in user's profile (role decides operator navigation).
export async function getMe(): Promise<UserResponse> {
  return (await apiClient.get<UserResponse>("/users/me")).data;
}
