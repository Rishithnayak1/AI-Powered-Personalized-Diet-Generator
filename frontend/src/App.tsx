import { useState, useEffect } from "react";

import AuthPage from "./components/AuthPage";
import Onboarding from "./components/Onboarding";
import Dashboard from "./components/Dashboard";

import {
  getCurrentUser,
  logoutUser
} from "./services/auth";

import {
  loadSavedProfile,
  saveUserProfile,
} from "./services/savedProfile";

import type { AuthUser } from "./services/auth";
import type { UserProfile } from "./types/profile";

import {
  Leaf,
  ArrowRight,
  CalendarDays,
  ChartNoAxesCombined,
  MessageCircle,
  Menu,
  X,
} from "lucide-react";


const features = [
  {
    icon: CalendarDays,
    title: "Personalized Meal Plans",
    description:
      "Discover balanced South Indian meal plans designed around your nutritional needs.",
  },
  {
    icon: ChartNoAxesCombined,
    title: "Nutrition Tracking",
    description:
      "Monitor your daily calories, protein, carbohydrates, fats and fibre.",
  },
  {
    icon: MessageCircle,
    title: "Smart Diet Assistant",
    description:
      "Ask nutrition questions and request changes to your meal timetable.",
  },
];


export default function App() {

  const [menuOpen, setMenuOpen] = useState(false);

  const [showOnboarding, setShowOnboarding] =
    useState(false);

  const [editingProfile, setEditingProfile] =
    useState(false);

  const [userProfile, setUserProfile] =
    useState<UserProfile | null>(null);

  const [authUser, setAuthUser] =
    useState<AuthUser | null>(null);

  const [authMode, setAuthMode] =
    useState<"login" | "register" | null>(null);

  const [checkingSession, setCheckingSession] =
    useState(true);


  // Restore existing login session.

  useEffect(() => {

    let active = true;

    async function restoreSession() {

      try {

        const user = await getCurrentUser();

        if (!active || !user) {
          return;
        }

        setAuthUser(user);

        const profile = await loadSavedProfile();

        if (active) {

          setUserProfile(profile);
          setShowOnboarding(profile === null);

        }

      } catch {

        console.warn(
          "Unable to restore session or profile"
        );

      } finally {

        if (active) {
          setCheckingSession(false);
        }

      }
    }

    void restoreSession();

    return () => {
      active = false;
    };

  }, []);


  // Load saved profile.

  async function loadUserProfile() {

    setCheckingSession(true);

    try {

      const profile = await loadSavedProfile();

      setUserProfile(profile);
      setShowOnboarding(profile === null);

    } catch {

      window.alert(
        "Unable to load profile. Please try again."
      );

    } finally {

      setCheckingSession(false);

    }
  }


  // Handle successful authentication.

  function handleAuthenticated(user: AuthUser) {

    setAuthUser(user);
    setAuthMode(null);
    setMenuOpen(false);
    setEditingProfile(false);

    void loadUserProfile();

  }


  // Handle Get Started button.

  function handleGetStarted() {

    if (authUser) {

      void loadUserProfile();

    } else {

      setAuthMode("register");

    }
  }


  // Handle Login and Logout button.

  function handleLoginButton() {

    if (authUser) {

      void exitDashboard();

    } else {

      setMenuOpen(false);
      setAuthMode("login");

    }
  }


  // Save new or edited nutrition profile.

  async function completeOnboarding(
    profile: UserProfile
  ) {

    try {

      const savedProfile = await saveUserProfile(profile);

      setUserProfile(savedProfile);

      setShowOnboarding(false);

      setEditingProfile(false);

    } catch {

      window.alert(
        "Unable to save your profile. Please try again."
      );

    }
  }


  // Logout and clear application state.

  async function exitDashboard() {

    try {

      await logoutUser();

      setAuthUser(null);
      setUserProfile(null);
      setShowOnboarding(false);
      setEditingProfile(false);
      setAuthMode(null);
      setMenuOpen(false);

    } catch {

      window.alert(
        "Unable to log out. Please try again."
      );

    }
  }


  // Return to login after password change
  // or session expiration.

  function handleSignInRequired(message: string) {

    setAuthUser(null);
    setUserProfile(null);
    setShowOnboarding(false);
    setEditingProfile(false);
    setMenuOpen(false);
    setAuthMode("login");

    window.alert(message);

  }


  // Loading screen.

  if (checkingSession) {

    return (

      <div className="min-h-screen flex items-center justify-center bg-[#FAFCF8]">

        <p className="text-green-700">
          Loading POSHIKA...
        </p>

      </div>

    );
  }


  // Login and registration.

  if (authMode !== null && !authUser) {

    return (

      <AuthPage
        initialMode={authMode}
        onAuthenticated={handleAuthenticated}
        onBack={() => setAuthMode(null)}
      />

    );
  }


  // Edit existing nutrition profile.

  if (authUser && userProfile && editingProfile) {

    return (

      <Onboarding
        initialValues={userProfile}
        onComplete={completeOnboarding}
        onBack={() => setEditingProfile(false)}
      />

    );
  }


  // Dashboard for authenticated users.

  if (authUser && userProfile) {

    return (

      <Dashboard
        profile={userProfile}
        user={authUser}
        onExit={() => void exitDashboard()}
        onEditProfile={() => setEditingProfile(true)}
        onNameUpdated={setAuthUser}
        onSignInRequired={handleSignInRequired}
      />

    );
  }


  // New user onboarding.

  if (authUser && showOnboarding) {

    return (

      <Onboarding
        onComplete={completeOnboarding}
        onBack={() => setShowOnboarding(false)}
      />

    );
  }


  // Landing page.

  return (

    <div className="min-h-screen bg-[#FAFCF8] text-[#183B2D]">

      <header className="mx-auto flex max-w-7xl items-center justify-between px-6 py-6 md:px-12">

        <a href="/" className="flex items-center gap-2">

          <div className="rounded-xl bg-[#E4F1E6] p-2">

            <Leaf
              size={25}
              className="text-[#286B47]"
            />

          </div>

          <span className="text-2xl font-bold tracking-tight">
            NutriAI
          </span>

        </a>


        <nav className="hidden items-center gap-8 md:flex">

          <a
            href="#features"
            className="hover:text-green-700"
          >
            Features
          </a>

          <a
            href="#about"
            className="hover:text-green-700"
          >
            About
          </a>

          <a
            href="#how-it-works"
            className="hover:text-green-700"
          >
            How It Works
          </a>

        </nav>


        <button
          type="button"
          onClick={handleLoginButton}
          className="hidden rounded-full border border-[#286B47] px-7 py-2.5 font-medium hover:bg-green-50 md:block"
        >

          {authUser ? "Logout" : "Login"}

        </button>


        <button
          type="button"
          className="md:hidden"
          onClick={() => setMenuOpen(!menuOpen)}
          aria-label="Toggle navigation"
          aria-expanded={menuOpen}
        >

          {menuOpen ? <X /> : <Menu />}

        </button>

      </header>


      {/* Mobile navigation */}

      {menuOpen && (

        <nav className="flex flex-col gap-4 border-t border-green-100 bg-white px-6 py-5 md:hidden">

          <a
            href="#features"
            onClick={() => setMenuOpen(false)}
          >
            Features
          </a>

          <a
            href="#about"
            onClick={() => setMenuOpen(false)}
          >
            About
          </a>

          <a
            href="#how-it-works"
            onClick={() => setMenuOpen(false)}
          >
            How It Works
          </a>


          <button
            type="button"
            onClick={handleLoginButton}
            className="text-left font-medium text-green-700"
          >

            {authUser ? "Logout" : "Login"}

          </button>

        </nav>

      )}


      <main>

        {/* Hero section */}

        <section className="relative overflow-hidden px-6 py-20 text-center md:py-28">

          <div className="absolute -left-32 top-8 h-80 w-80 rounded-full bg-green-100/50 blur-3xl" />

          <div className="absolute -right-24 bottom-0 h-96 w-96 rounded-full bg-emerald-100/60 blur-3xl" />


          <div className="relative mx-auto max-w-4xl">

            <span className="inline-block rounded-full bg-[#E5F2E8] px-5 py-2 text-sm font-medium text-[#286B47]">

              PLAN • TRACK • EAT HEALTHY

            </span>


            <h1 className="mt-8 text-4xl font-bold leading-tight tracking-tight md:text-6xl">

              Your Personalized

              <span className="block text-[#34845A]">
                Nutrition Companion
              </span>

            </h1>


            <p className="mx-auto mt-7 max-w-2xl text-base leading-8 text-gray-600 md:text-lg">

              Healthy eating begins with understanding your body.
              Discover personalized South Indian meal plans,
              nutritional insights and smarter ways to reach
              your fitness goals.

            </p>


            <button
              type="button"
              onClick={handleGetStarted}
              className="mt-10 inline-flex items-center gap-3 rounded-full bg-[#245C40] px-9 py-4 font-semibold text-white shadow-lg shadow-green-900/10 transition hover:bg-[#194A32]"
            >

              Get Started

              <ArrowRight size={19} />

            </button>


            <p className="mt-5 text-sm text-gray-500">

              Personalized nutrition, made simple.

            </p>

          </div>

        </section>


        {/* Features */}

        <section
          id="features"
          className="mx-auto max-w-7xl px-6 py-20 md:px-12"
        >

          <div className="text-center">

            <p className="font-medium text-[#34845A]">

              WHY NUTRIAI?

            </p>

            <h2 className="mt-3 text-3xl font-bold md:text-4xl">

              Everything you need to eat smarter

            </h2>

          </div>


          <div className="mt-12 grid gap-6 md:grid-cols-3">

            {features.map((feature) => {

              const Icon = feature.icon;

              return (

                <article
                  key={feature.title}
                  className="rounded-3xl border border-green-100 bg-white p-8 shadow-sm transition hover:shadow-md"
                >

                  <div className="mb-6 inline-flex rounded-2xl bg-[#E7F3E9] p-4">

                    <Icon
                      className="text-[#286B47]"
                      size={27}
                    />

                  </div>


                  <h3 className="text-xl font-semibold">

                    {feature.title}

                  </h3>


                  <p className="mt-4 leading-7 text-gray-600">

                    {feature.description}

                  </p>

                </article>

              );
            })}

          </div>

        </section>


        {/* About */}

        <section
          id="about"
          className="bg-[#EAF4EB] px-6 py-20 text-center"
        >

          <div className="mx-auto max-w-3xl">

            <h2 className="text-3xl font-bold">

              Nutrition that fits your lifestyle

            </h2>


            <p className="mt-6 leading-8 text-gray-600">

              NutriAI combines nutritional calculations,
              curated South Indian food data and
              constraint-based meal planning to help
              users make informed dietary choices.

            </p>

          </div>

        </section>


        {/* How it works */}

        <section
          id="how-it-works"
          className="mx-auto max-w-5xl px-6 py-20 text-center"
        >

          <h2 className="text-3xl font-bold">

            How NutriAI Works

          </h2>


          <div className="mt-12 grid gap-6 md:grid-cols-3">

            {[
              [
                "01",
                "Create Your Profile",
                "Enter your personal details and dietary preferences.",
              ],
              [
                "02",
                "Generate Your Plan",
                "Receive a meal timetable based on your selected constraints.",
              ],
              [
                "03",
                "Track and Adjust",
                "Log meals and request changes using the diet assistant.",
              ],
            ].map(([number, title, description]) => (

              <div
                key={number}
                className="rounded-2xl bg-white p-6"
              >

                <span className="text-3xl font-bold text-[#34845A]">

                  {number}

                </span>


                <h3 className="mt-4 text-xl font-semibold">

                  {title}

                </h3>


                <p className="mt-3 text-gray-600">

                  {description}

                </p>

              </div>

            ))}

          </div>

        </section>

      </main>


      <footer className="border-t border-green-100 px-6 py-8 text-center text-sm text-gray-500">

        © {new Date().getFullYear()} NutriAI.
        Personalized Nutrition Companion.

      </footer>

    </div>

  );
}