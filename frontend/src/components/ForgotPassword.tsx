import { useState } from "react";
import type { FormEvent } from "react";
import {
  ArrowLeft,
  KeyRound,
  Eye,
  EyeOff
} from "lucide-react";

import {
  requestPasswordReset,
  resetUserPassword
} from "../services/auth";


interface ForgotPasswordProps {
  initialEmail?: string;
  onBack: () => void;
  onComplete: (email: string) => void;
}


export default function ForgotPassword({
  initialEmail = "",
  onBack,
  onComplete
}: ForgotPasswordProps) {

  const [step, setStep] =
    useState<"email" | "reset">("email");

  const [email, setEmail] = useState(initialEmail);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");


  const inputStyle =
    "w-full rounded-xl border border-green-200 " +
    "px-4 py-3 outline-none focus:border-green-600";


  async function sendCode() {

    setError("");
    setNotice("");
    setLoading(true);

    try {

      const result = await requestPasswordReset(
        email.trim()
      );

      setCode("");
      setStep("reset");
      setNotice(result.message);

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Unable to request recovery code."
      );

    } finally {

      setLoading(false);

    }
  }


  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {

    event.preventDefault();

    if (step === "email") {

      await sendCode();
      return;

    }

    setError("");
    setNotice("");

    if (password.length < 8 || password.length > 128) {

      setError(
        "Password must contain 8 to 128 characters."
      );

      return;
    }

    if (password !== confirmPassword) {

      setError("Passwords do not match.");
      return;

    }

    setLoading(true);

    try {

      await resetUserPassword(
        email.trim(),
        code,
        password,
        confirmPassword
      );

      setPassword("");
      setConfirmPassword("");
      setCode("");

      onComplete(email.trim());

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Unable to reset password."
      );

    } finally {

      setLoading(false);

    }
  }


  return (

    <div className="min-h-screen bg-[#FAFCF8] flex items-center justify-center px-6 py-12">

      <div className="w-full max-w-md rounded-3xl bg-white p-8 shadow-lg border border-green-100">

        <button
          type="button"
          onClick={onBack}
          disabled={loading}
          className="flex items-center gap-2 text-green-700 mb-6"
        >

          <ArrowLeft size={18} />
          Back to Login

        </button>


        <div className="flex justify-center mb-4">

          <div className="rounded-2xl bg-green-100 p-4">

            <KeyRound
              size={32}
              className="text-green-700"
            />

          </div>

        </div>


        <h1 className="text-center text-3xl font-bold text-[#183B2D]">

          {step === "email"
            ? "Forgot Password?"
            : "Reset Password"}

        </h1>


        <p className="mt-3 text-center text-sm text-gray-600">

          {step === "email"
            ? "Enter your registered email address."
            : "Enter your recovery code and new password."}

        </p>


        <form
          onSubmit={handleSubmit}
          className="mt-8 space-y-5"
        >

          <div>

            <label htmlFor="recovery-email">
              Email Address
            </label>

            <input
              id="recovery-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="email"
              readOnly={step === "reset"}
              disabled={loading}
              className={inputStyle}
              required
            />

          </div>


          {step === "reset" && (

            <>

              <div>

                <label htmlFor="recovery-code">
                  Recovery OTP
                </label>

                <input
                  id="recovery-code"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  value={code}
                  onChange={(e) =>
                    setCode(
                      e.target.value
                        .replace(/[^0-9]/g, "")
                        .slice(0, 8)
                    )
                  }
                  placeholder="00000000"
                  minLength={8}
                  maxLength={8}
                  pattern="[0-9]{8}"
                  disabled={loading}
                  className={`${inputStyle} text-center text-2xl tracking-widest`}
                  required
                />

                <p className="mt-2 text-xs text-gray-500">
                  Recovery codes are valid for 10 minutes.
                </p>

              </div>


              <div>

                <label htmlFor="new-password">
                  New Password
                </label>

                <div className="relative">

                  <input
                    id="new-password"
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(e) =>
                      setPassword(e.target.value)
                    }
                    autoComplete="new-password"
                    minLength={8}
                    maxLength={128}
                    disabled={loading}
                    className={`${inputStyle} pr-12`}
                    required
                  />

                  <button
                    type="button"
                    onClick={() =>
                      setShowPassword(!showPassword)
                    }
                    aria-label={
                      showPassword
                        ? "Hide password"
                        : "Show password"
                    }
                    className="absolute right-4 top-1/2 -translate-y-1/2 text-gray-500"
                  >

                    {showPassword
                      ? <EyeOff size={20} />
                      : <Eye size={20} />}

                  </button>

                </div>

              </div>


              <div>

                <label htmlFor="confirm-new-password">
                  Confirm New Password
                </label>

                <input
                  id="confirm-new-password"
                  type={showPassword ? "text" : "password"}
                  value={confirmPassword}
                  onChange={(e) =>
                    setConfirmPassword(e.target.value)
                  }
                  autoComplete="new-password"
                  minLength={8}
                  maxLength={128}
                  disabled={loading}
                  className={inputStyle}
                  required
                />

                {confirmPassword && (

                  <p className={
                    password === confirmPassword
                      ? "mt-2 text-sm text-green-600"
                      : "mt-2 text-sm text-red-600"
                  }>

                    {password === confirmPassword
                      ? "Passwords match"
                      : "Passwords do not match"}

                  </p>

                )}

              </div>

            </>

          )}


          {notice && (

            <p role="status" className="text-sm text-green-700">
              {notice}
            </p>

          )}


          {error && (

            <p role="alert" className="text-sm text-red-600">
              {error}
            </p>

          )}


          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-[#245C40] py-3 font-semibold text-white hover:bg-[#194A32] disabled:opacity-50"
          >

            {loading
              ? "Please wait..."
              : step === "email"
                ? "Send Recovery Code"
                : "Reset Password"}

          </button>

        </form>


        {step === "reset" && (

          <div className="mt-6 text-center text-sm">

            <button
              type="button"
              onClick={sendCode}
              disabled={loading}
              className="font-semibold text-green-700"
            >

              Resend OTP

            </button>

            <p className="mt-2 text-xs text-gray-500">
              Wait at least 60 seconds before resending.
            </p>

          </div>

        )}

      </div>

    </div>

  );
}
