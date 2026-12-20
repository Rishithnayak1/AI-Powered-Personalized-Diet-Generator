import { useState } from "react";
import type { FormEvent } from "react";
import ForgotPassword from "./ForgotPassword";

import {
  Leaf,
  ArrowLeft,
  Eye,
  EyeOff,
  MailCheck,
} from "lucide-react";

import {
  AuthError,
  loginUser,
  registerUser,
  requestVerification,
  verifyEmail,
} from "../services/auth";

import type { AuthUser } from "../services/auth";


interface AuthPageProps {
  initialMode: "login" | "register";
  onAuthenticated: (user: AuthUser) => void;
  onBack: () => void;
}


type AuthMode = "login" | "register" | "verify";


export default function AuthPage({
  initialMode,
  onAuthenticated,
  onBack,
}: AuthPageProps) {

  const [mode, setMode] =
    useState<AuthMode>(initialMode);

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [otp, setOtp] = useState("");

  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [showForgotPassword, setShowForgotPassword] =
  useState(false);


  const inputStyle =
    "w-full rounded-xl border border-green-200 " +
    "px-4 py-3 outline-none focus:border-green-600";


  async function beginVerification() {

    setMode("verify");
    setError("");
    setNotice("");

    try {

      const result = await requestVerification(
        email.trim(),
        password
      );

      if (result.email_verified) {

        setMode("login");
        setNotice("Your email is already verified.");

      } else {

        setOtp("");
        setNotice(
          "Verification code requested. Check your inbox."
        );
      }

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Unable to request verification code."
      );
    }
  }


  async function handleResend() {

    setLoading(true);

    try {
      await beginVerification();

    } finally {
      setLoading(false);
    }
  }


  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {

    event.preventDefault();

    setError("");
    setNotice("");

    if (mode === "register") {

      if (password.length < 8) {

        setError(
          "Password must contain at least 8 characters."
        );

        return;
      }

      if (password !== confirmPassword) {

        setError("Passwords do not match.");

        return;
      }
    }

    setLoading(true);

    try {

      // New user registration.

      if (mode === "register") {

        await registerUser(
          fullName,
          email.trim(),
          password
        );

        await beginVerification();

        return;
      }

      // Email OTP verification.

      if (mode === "verify") {

        await verifyEmail(
          email.trim(),
          password,
          otp
        );

        setOtp("");
        setMode("login");

        setNotice(
          "Email verified successfully."
        );
      }

      // Login after email verification
      // or normal login for an existing user.

      const result = await loginUser(
        email.trim(),
        password
      );

      onAuthenticated(result.user);

    } catch (err) {

      if (
        err instanceof AuthError &&
        err.code === "EMAIL_VERIFICATION_REQUIRED"
      ) {

        await beginVerification();

      } else {

        setError(
          err instanceof Error
            ? err.message
            : "Something went wrong."
        );
      }

    } finally {

      setLoading(false);
    }
  }


  function switchMode() {

    setMode(
      mode === "login" ? "register" : "login"
    );

    setPassword("");
    setConfirmPassword("");
    setOtp("");
    setError("");
    setNotice("");
    setShowPassword(false);
  }
    if (showForgotPassword) {

    return (
      <ForgotPassword
        initialEmail={email}

        onBack={() => {
          setShowForgotPassword(false);
          setMode("login");
        }}

        onComplete={(updatedEmail) => {

          setEmail(updatedEmail);
          setPassword("");
          setConfirmPassword("");
          setOtp("");
          setError("");
          setShowPassword(false);
          setMode("login");
          setShowForgotPassword(false);

          setNotice(
            "Password reset successfully. Please log in."
          );
        }}
      />
    );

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
          Back

        </button>


        <div className="flex justify-center mb-4">

          <div className="rounded-2xl bg-green-100 p-4">

            {mode === "verify"
              ? (
                <MailCheck
                  size={32}
                  className="text-green-700"
                />
              )
              : (
                <Leaf
                  size={32}
                  className="text-green-700"
                />
              )}

          </div>

        </div>


        <h1 className="text-center text-3xl font-bold text-[#183B2D]">

          {mode === "login"
            ? "Welcome Back"
            : mode === "register"
              ? "Create Account"
              : "Verify Your Email"}

        </h1>


        <form
          onSubmit={handleSubmit}
          className="mt-8 space-y-5"
        >

          {mode === "verify" ? (

            <>

              <p className="text-center text-gray-600">

                Enter the six-digit verification code
                sent to:

              </p>


              <p className="text-center font-semibold break-all">
                {email}
              </p>


              <input
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                value={otp}
                onChange={(e) =>
                  setOtp(
                    e.target.value
                      .replace(/[^0-9]/g, "")
                      .slice(0, 6)
                  )
                }
                placeholder="000000"
                maxLength={6}
                minLength={6}
                pattern="[0-9]{6}"
                aria-label="Six-digit verification code"
                className={`${inputStyle} text-center text-3xl tracking-[0.3em]`}
                required
              />


              <p className="text-center text-xs text-gray-500">
                Your OTP is valid for 10 minutes.
              </p>

            </>

          ) : (

            <>

              {mode === "register" && (

                <div>

                  <label htmlFor="name">
                    Full Name
                  </label>

                  <input
                    id="name"
                    type="text"
                    value={fullName}
                    onChange={(e) =>
                      setFullName(e.target.value)
                    }
                    autoComplete="name"
                    className={inputStyle}
                    minLength={2}
                    maxLength={100}
                    required
                  />

                </div>

              )}


              <div>

                <label htmlFor="email">
                  Email Address
                </label>

                <input
                  id="email"
                  type="email"
                  value={email}
                  onChange={(e) =>
                    setEmail(e.target.value)
                  }
                  autoComplete="email"
                  className={inputStyle}
                  required
                />

              </div>


              <div>

                <label htmlFor="password">
                  Password
                </label>

                <div className="relative">

                  <input
                    id="password"
                    type={
                      showPassword
                        ? "text"
                        : "password"
                    }
                    value={password}
                    onChange={(e) =>
                      setPassword(e.target.value)
                    }
                    autoComplete={
                      mode === "register"
                        ? "new-password"
                        : "current-password"
                    }
                    minLength={
                      mode === "register" ? 8 : 1
                    }
                    maxLength={128}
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


              {mode === "register" && (

                <div>

                  <label htmlFor="confirm-password">
                    Confirm Password
                  </label>

                  <input
                    id="confirm-password"
                    type={
                      showPassword
                        ? "text"
                        : "password"
                    }
                    value={confirmPassword}
                    onChange={(e) =>
                      setConfirmPassword(e.target.value)
                    }
                    autoComplete="new-password"
                    className={inputStyle}
                    minLength={8}
                    maxLength={128}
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

              )}

            </>

          )}

          {mode === "login" && (

            <div className="text-right">

              <button
                type="button"
                disabled={loading}
                onClick={() => {

                  setPassword("");
                  setConfirmPassword("");
                  setOtp("");
                  setError("");
                  setNotice("");
                  setShowPassword(false);
                  setShowForgotPassword(true);

                }}
                className="text-sm font-semibold text-green-700 hover:underline"
              >

                Forgot Password?

              </button>

            </div>

          )}
          {notice && (

            <p
              role="status"
              className="text-sm text-green-700"
            >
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
              : mode === "login"
                ? "Login"
                : mode === "register"
                  ? "Create Account"
                  : "Verify and Login"}

          </button>

        </form>


        {mode === "verify" && (

          <div className="mt-6 text-center text-sm">

            Didn't receive the code?{" "}

            <button
              type="button"
              onClick={handleResend}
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


        <div className="mt-6 text-center text-sm">

          {mode === "login"
            ? "Don't have an account? "
            : mode === "register"
              ? "Already have an account? "
              : ""}

          <button
            type="button"
            disabled={loading}
            onClick={switchMode}
            className="font-semibold text-green-700"
          >

            {mode === "login"
              ? "Register"
              : "Back to Login"}

          </button>

        </div>

      </div>

    </div>
  );
}