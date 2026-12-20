import type { UserProfile } from "../types/profile";

const API_URL = import.meta.env.DEV
  ? ""
  : (import.meta.env.VITE_API_BASE_URL || "")
      .replace(/\/$/, "");


export async function loadSavedProfile():
  Promise<UserProfile | null> {

  const response = await fetch(
    `${API_URL}/api/profile`,
    {
      credentials: "include",
    }
  );

  if (!response.ok) {
    throw new Error("Unable to load saved profile");
  }

  const data = await response.json();

  return data.profile;
}


export async function saveUserProfile(
  profile: UserProfile
): Promise<UserProfile> {

  const response = await fetch(
    `${API_URL}/api/profile`,
    {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(profile),
    }
  );

  if (!response.ok) {
    throw new Error("Unable to save profile");
  }

  const data = await response.json();

  return data.profile;
}