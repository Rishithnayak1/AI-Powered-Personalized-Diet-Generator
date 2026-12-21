import { useState } from "react";
import type { FormEvent } from "react";
import { Eye, EyeOff, UserRound, LockKeyhole } from "lucide-react";

import {
  AuthError,
  updateUserName,
  changeUserPassword
} from "../services/auth";

import type { AuthUser } from "../services/auth";


interface AccountSettingsProps {
  user: AuthUser;
  onNameUpdated: (user: AuthUser) => void;
  onSignInRequired: (message: string) => void;
}


export default function AccountSettings({
  user,
  onNameUpdated,
  onSignInRequired
}: AccountSettingsProps) {

  const [fullName, setFullName] =
    useState(user.full_name);

  const [currentPassword, setCurrentPassword] =
    useState("");

  const [newPassword, setNewPassword] =
    useState("");

  const [confirmPassword, setConfirmPassword] =
    useState("");

  const [showPassword, setShowPassword] =
    useState(false);

  const [busy, setBusy] =
    useState<"name" | "password" | null>(null);

  const [nameNotice, setNameNotice] = useState("");
  const [nameError, setNameError] = useState("");
  const [passwordError, setPasswordError] = useState("");


  const inputStyle =
    "w-full rounded-xl border border-green-200 " +
    "px-4 py-3 outline-none focus:border-green-600";


  async function handleNameUpdate(
    event: FormEvent<HTMLFormElement>
  ) {

    event.preventDefault();

    if (busy) return;

    setNameError("");
    setNameNotice("");

    if (fullName.trim().length < 2) {

      setNameError("Enter a valid full name.");
      return;

    }

    setBusy("name");

    try {

      const result = await updateUserName(
        fullName.trim()
      );

      setFullName(result.user.full_name);

      onNameUpdated(result.user);

      setNameNotice(
        result.message || "Name updated successfully."
      );

    } catch (err) {

      if (
        err instanceof AuthError &&
        err.status === 401
      ) {

        onSignInRequired(
          "Your session has expired. Please log in again."
        );

        return;
      }

      setNameError(
        err instanceof Error
          ? err.message
          : "Unable to update your name."
      );

    } finally {

      setBusy(null);

    }
  }


  async function handlePasswordChange(
    event: FormEvent<HTMLFormElement>
  ) {

    event.preventDefault();

    if (busy) return;

    setPasswordError("");

    if (
      newPassword.length < 8 ||
      newPassword.length > 128
    ) {

      setPasswordError(
        "Password must contain 8 to 128 characters."
      );

      return;
    }

    if (newPassword !== confirmPassword) {

      setPasswordError("Passwords do not match.");
      return;

    }

    if (currentPassword === newPassword) {

      setPasswordError(
        "New password must be different from the current password."
      );

      return;
    }

    setBusy("password");

    try {

      const result = await changeUserPassword(
        currentPassword,
        newPassword,
        confirmPassword
      );

      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setShowPassword(false);

      onSignInRequired(result.message);

    } catch (err) {

      if (
        err instanceof AuthError &&
        err.status === 401
      ) {

        onSignInRequired(
          "Your session has expired. Please log in again."
        );

        return;
      }

      setPasswordError(
        err instanceof Error
          ? err.message
          : "Unable to change password."
      );

    } finally {

      setBusy(null);

    }
  }


  return (

    <div className="grid gap-5">


      {/* Personal information */}

      <section className="rounded-2xl border border-green-100 bg-white p-6">

        <div className="mb-5 flex items-center gap-3">

          <UserRound
            size={22}
            className="text-green-700"
          />

          <h2 className="text-xl font-semibold text-green-950">
            Account Information
          </h2>

        </div>


        <form
          onSubmit={handleNameUpdate}
          className="space-y-4"
        >

          <div>

            <label htmlFor="account-name">
              Full Name
            </label>

            <input
              id="account-name"
              type="text"
              value={fullName}
              onChange={(e) =>
                setFullName(e.target.value)
              }
              autoComplete="name"
              minLength={2}
              maxLength={100}
              disabled={busy !== null}
              className={inputStyle}
              required
            />

          </div>


          <div>

            <label htmlFor="account-email">
              Registered Email
            </label>

            <input
              id="account-email"
              type="email"
              value={user.email}
              readOnly
              className={`${inputStyle} bg-gray-100`}
            />

            <p className="mt-2 text-xs text-gray-500">

              Your verified email address cannot be changed here.

            </p>

          </div>


          {nameNotice && (

            <p
              role="status"
              className="text-sm text-green-700"
            >

              {nameNotice}

            </p>

          )}


          {nameError && (

            <p
              role="alert"
              className="text-sm text-red-600"
            >

              {nameError}

            </p>

          )}


          <button
            type="submit"
            disabled={
              busy !== null ||
              fullName.trim() === user.full_name
            }
            className="rounded-xl bg-[#245C40] px-6 py-3 font-semibold text-white hover:bg-[#194A32] disabled:opacity-50"
          >

            {busy === "name"
              ? "Saving..."
              : "Save Name"}

          </button>

        </form>

      </section>


      {/* Change password */}

      <section className="rounded-2xl border border-green-100 bg-white p-6">

        <div className="mb-5 flex items-center gap-3">

          <LockKeyhole
            size={22}
            className="text-green-700"
          />

          <h2 className="text-xl font-semibold text-green-950">
            Change Password
          </h2>

        </div>


        <form
          onSubmit={handlePasswordChange}
          className="space-y-4"
        >

          <div>

            <label htmlFor="current-password">
              Current Password
            </label>

            <input
              id="current-password"
              type={showPassword ? "text" : "password"}
              value={currentPassword}
              onChange={(e) =>
                setCurrentPassword(e.target.value)
              }
              autoComplete="current-password"
              maxLength={128}
              disabled={busy !== null}
              className={inputStyle}
              required
            />

          </div>


          <div>

            <label htmlFor="account-new-password">
              New Password
            </label>

            <input
              id="account-new-password"
              type={showPassword ? "text" : "password"}
              value={newPassword}
              onChange={(e) =>
                setNewPassword(e.target.value)
              }
              autoComplete="new-password"
              minLength={8}
              maxLength={128}
              disabled={busy !== null}
              className={inputStyle}
              required
            />

          </div>


          <div>

            <label htmlFor="account-confirm-password">
              Confirm New Password
            </label>

            <input
              id="account-confirm-password"
              type={showPassword ? "text" : "password"}
              value={confirmPassword}
              onChange={(e) =>
                setConfirmPassword(e.target.value)
              }
              autoComplete="new-password"
              minLength={8}
              maxLength={128}
              disabled={busy !== null}
              className={inputStyle}
              required
            />


            {confirmPassword && (

              <p className={
                newPassword === confirmPassword
                  ? "mt-2 text-sm text-green-600"
                  : "mt-2 text-sm text-red-600"
              }>

                {newPassword === confirmPassword
                  ? "Passwords match"
                  : "Passwords do not match"}

              </p>

            )}

          </div>


          <button
            type="button"
            onClick={() =>
              setShowPassword(!showPassword)
            }
            className="flex items-center gap-2 text-sm font-medium text-green-700"
          >

            {showPassword
              ? <EyeOff size={18} />
              : <Eye size={18} />}

            {showPassword
              ? "Hide passwords"
              : "Show passwords"}

          </button>


          {passwordError && (

            <p
              role="alert"
              className="text-sm text-red-600"
            >

              {passwordError}

            </p>

          )}


          <p className="text-sm text-gray-500">

            Changing your password will sign you out.
            You will need to log in again using your new password.

          </p>


          <button
            type="submit"
            disabled={busy !== null}
            className="rounded-xl bg-[#245C40] px-6 py-3 font-semibold text-white hover:bg-[#194A32] disabled:opacity-50"
          >

            {busy === "password"
              ? "Updating..."
              : "Change Password"}

          </button>

        </form>

      </section>

    </div>

  );
}