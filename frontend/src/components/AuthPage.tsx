import { useState } from "react";
import type { FormEvent } from "react";

import {
  Leaf,
  ArrowLeft,
  Eye,
  EyeOff,
} from "lucide-react";

import {
  loginUser,
  registerUser,
} from "../services/auth";

import type { AuthUser } from "../services/auth";


interface AuthPageProps {
  initialMode: "login" | "register";
  onAuthenticated: (user: AuthUser) => void;
  onBack: () => void;
}


export default function AuthPage({
  initialMode,
  onAuthenticated,
  onBack,
}: AuthPageProps) {

  const [mode, setMode] = useState(initialMode);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const [confirmPassword, setConfirmPassword] =
    useState("");

  const [showPassword, setShowPassword] =
    useState(false);

  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);


  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {

    event.preventDefault();
    setError("");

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

    let registered = false;

    try {

      if (mode === "register") {

        await registerUser(
          fullName,
          email.trim(),
          password
        );

        registered = true;
      }

      const result = await loginUser(
        email.trim(),
        password
      );

      onAuthenticated(result.user);

    } catch (err) {

      if (registered) {

        setMode("login");
        setConfirmPassword("");
        setPassword("");

        setError(
          "Account created. Please log in."
        );

      } else {

        setError(
          err instanceof Error
            ? err.message
            : "Something went wrong"
        );
      }

    } finally {
      setLoading(false);
    }
  }


  const inputStyle =
    "w-full rounded-xl border border-green-200 " +
    "px-4 py-3 outline-none focus:border-green-600";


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

            <Leaf
              size={32}
              className="text-green-700"
            />

          </div>

        </div>


        <h1 className="text-center text-3xl font-bold text-[#183B2D]">

          {mode === "login"
            ? "Welcome Back"
            : "Create Account"}

        </h1>


        <form
          onSubmit={handleSubmit}
          className="mt-8 space-y-5"
        >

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
                type={showPassword ? "text" : "password"}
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

            {mode === "register" && (
              <p className="mt-1 text-xs text-gray-500">
                Minimum 8 characters
              </p>
            )}

          </div>


          {mode === "register" && (

            <div>

              <label htmlFor="confirm-password">
                Confirm Password
              </label>

              <input
                id="confirm-password"
                type={showPassword ? "text" : "password"}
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


          {error && (

            <p
              role="alert"
              className="text-sm text-red-600"
            >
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
                : "Create Account"}

          </button>

        </form>


        <div className="mt-6 text-center text-sm">

          {mode === "login"
            ? "Don't have an account? "
            : "Already have an account? "}


          <button
            type="button"
            disabled={loading}
            onClick={() => {

              setMode(
                mode === "login"
                  ? "register"
                  : "login"
              );

              setError("");
              setPassword("");
              setConfirmPassword("");
              setShowPassword(false);

            }}
            className="font-semibold text-green-700"
          >

            {mode === "login"
              ? "Register"
              : "Login"}

          </button>

        </div>

      </div>

    </div>

  );
}