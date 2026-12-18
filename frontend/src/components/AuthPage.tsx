import { useState } from "react";
import type { FormEvent } from "react";
import { Leaf, ArrowLeft } from "lucide-react";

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
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();
    setError("");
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
            <Leaf size={32} className="text-green-700" />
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
              <label htmlFor="name">Full Name</label>
              <input
                id="name"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                autoComplete="name"
                className={inputStyle}
                minLength={2}
                maxLength={100}
                required
              />
            </div>
          )}

          <div>
            <label htmlFor="email">Email Address</label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="email"
              className={inputStyle}
              required
            />
          </div>

          <div>
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={
                mode === "register"
                  ? "new-password"
                  : "current-password"
              }
              minLength={mode === "register" ? 12 : 1}
              maxLength={128}
              className={inputStyle}
              required
            />
          </div>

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
                mode === "login" ? "register" : "login"
              );
              setError("");
              setPassword("");
            }}
            className="font-semibold text-green-700"
          >
            {mode === "login" ? "Register" : "Login"}
          </button>
        </div>

      </div>
    </div>
  );
}