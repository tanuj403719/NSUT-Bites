import { apiClient } from "@/services/apiClient";
import type {
  LoginRequest,
  RegisterChallengeResponse,
  RegisterRequest,
  RegisterVerifyRequest,
  RegisterVerifyResponse,
  TokenResponse,
  UserResponse,
} from "@/types/api";

// POST /auth/login: exchanges e-mail + password for an NSUT Bites JWT.
export async function login(body: LoginRequest): Promise<TokenResponse> {
  return (await apiClient.post<TokenResponse>("/auth/login", body)).data;
}

// POST /auth/register/start: sign-up step 1. Emails a six-digit code; NO account exists yet.
export async function startRegistration(body: RegisterRequest): Promise<RegisterChallengeResponse> {
  return (await apiClient.post<RegisterChallengeResponse>("/auth/register/start", body)).data;
}

// POST /auth/register/verify: sign-up step 2. A correct code creates the verified account and returns a token.
export async function verifyRegistration(body: RegisterVerifyRequest): Promise<RegisterVerifyResponse> {
  return (await apiClient.post<RegisterVerifyResponse>("/auth/register/verify", body)).data;
}

// POST /auth/register/resend: emails a replacement code (the previous one stops working).
export async function resendRegistrationCode(challengeId: string): Promise<RegisterChallengeResponse> {
  return (await apiClient.post<RegisterChallengeResponse>("/auth/register/resend", { challenge_id: challengeId })).data;
}

// GET /users/me: the logged-in user's profile (role decides operator navigation).
export async function getMe(): Promise<UserResponse> {
  return (await apiClient.get<UserResponse>("/users/me")).data;
}
