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

async function authRequest(
  endpoint: string,
  body: object
): Promise<AuthResponse> {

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

  const data = await response.json();

  if (!response.ok) {
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Authentication failed"
    );
  }

  return data;
}

export function registerUser(
  fullName: string,
  email: string,
  password: string
) {
  return authRequest("register", {
    full_name: fullName,
    email,
    password,
  });
}

export function loginUser(
  email: string,
  password: string
) {
  return authRequest("login", {
    email,
    password,
  });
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