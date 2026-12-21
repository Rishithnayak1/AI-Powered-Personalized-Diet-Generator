const API_URL = import.meta.env.DEV
  ? ""
  : (import.meta.env.VITE_API_BASE_URL || "")
      .replace(/\/$/, "");


export interface AuthUser {
  id: number;
  full_name: string;
  email: string;
}


interface AuthResponse {
  success: boolean;
  message?: string;
  user: AuthUser;
}


interface VerificationResponse {
  success: boolean;
  email_verified: boolean;
  message: string;
}


export class AuthError extends Error {

  status: number;
  code: string | undefined;

  constructor(
    message: string,
    status: number,
    code?: string
  ) {
    super(message);
    this.status = status;
    this.code = code;
  }
}


async function authRequest<T>(
  endpoint: string,
  body: object
): Promise<T> {

  const response = await fetch(
    `${API_URL}/api/auth/${endpoint}`,
    {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    }
  );

  const data = await response.json().catch(() => null);

  if (!response.ok) {

    const detail = data?.detail;

    throw new AuthError(
      typeof detail === "string"
        ? detail
        : detail?.message || "Authentication failed",
      response.status,
      detail?.code
    );
  }

  return data;
}


export function registerUser(
  fullName: string,
  email: string,
  password: string
) {

  return authRequest<AuthResponse>(
    "register",
    {
      full_name: fullName,
      email,
      password,
    }
  );
}


export function loginUser(
  email: string,
  password: string
) {

  return authRequest<AuthResponse>(
    "login",
    { email, password }
  );
}


export function requestVerification(
  email: string,
  password: string
) {

  return authRequest<VerificationResponse>(
    "request-verification",
    { email, password }
  );
}


export function verifyEmail(
  email: string,
  password: string,
  code: string
) {

  return authRequest<VerificationResponse>(
    "verify-email",
    { email, password, code }
  );
}


export async function getCurrentUser():
  Promise<AuthUser | null> {

  const response = await fetch(
    `${API_URL}/api/auth/me`,
    {
      credentials: "include",
    }
  );

  if (response.status === 401) {
    return null;
  }

  if (!response.ok) {
    throw new Error("Unable to verify session");
  }

  const data: AuthResponse = await response.json();

  return data.user;
}


export async function logoutUser(): Promise<void> {

  const response = await fetch(
    `${API_URL}/api/auth/logout`,
    {
      method: "POST",
      credentials: "include",
    }
  );

  if (!response.ok) {
    throw new Error("Unable to log out");
  }
}
interface PasswordRecoveryResponse {
  success: boolean;
  message: string;
}


export function requestPasswordReset(
  email: string
) {

  return authRequest<PasswordRecoveryResponse>(
    "forgot-password",
    { email }
  );
}


export function resetUserPassword(
  email: string,
  code: string,
  newPassword: string,
  confirmPassword: string
) {

  return authRequest<PasswordRecoveryResponse>(
    "reset-password",
    {
      email,
      code,
      new_password: newPassword,
      confirm_password: confirmPassword
    }
  );
}

export function updateUserName(
  fullName: string
) {

  return authRequest<AuthResponse>(
    "update-name",
    {
      full_name: fullName
    }
  );
}


export function changeUserPassword(
  currentPassword: string,
  newPassword: string,
  confirmPassword: string
) {

  return authRequest<PasswordRecoveryResponse>(
    "change-password",
    {
      current_password: currentPassword,
      new_password: newPassword,
      confirm_password: confirmPassword
    }
  );
}