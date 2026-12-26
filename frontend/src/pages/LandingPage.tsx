import { Link } from "react-router-dom";
import { Brand } from "../components/Brand";
import { ExampleWave } from "../components/ExampleWave";
import { buttonClass, cx } from "../components/ui";
import { useAuth } from "../lib/auth";

export function LandingPage() {
  const { user } = useAuth();
  return (
    <div className="min-h-dvh bg-page">
      <header className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-5 py-5">
        <Brand />
        <Link
          to={user ? "/app" : "/login"}
          className={buttonClass("secondary")}
        >
          {user ? "Open your days" : "Sign in"}
        </Link>
      </header>
      <main>
        <section className="mx-auto max-w-6xl px-5 pt-8 pb-10">
          <h1 className="max-w-4xl text-5xl leading-[1.05] font-bold tracking-tight sm:text-6xl">
            A phone in the pocket knows how your day goes.
          </h1>
          <div className="mt-6 flex flex-wrap items-end justify-between gap-x-10 gap-y-5">
            <p className="max-w-xl text-lg">
              It sends its motion over the mobile network. The app recognizes
              sitting, walking, stairs and running, learns what is usual for
              you, and tells you when a day is different.
            </p>
            <Link
              to={user ? "/app" : "/register"}
              className={cx(buttonClass(), "h-12 px-6 text-base")}
            >
              {user ? "Open your days" : "Create an account"}
            </Link>
          </div>
        </section>
        <section className="bg-daylight">
          <div className="mx-auto max-w-6xl px-5 py-10">
            <ExampleWave />
            <p className="mt-4 max-w-prose text-sm">
              The acceleration of a real phone. The color is the answer of the
              network, which has never seen this person before. In the middle it
              takes a few steps for stairs.
            </p>
          </div>
        </section>
        <section className="mx-auto grid max-w-6xl gap-x-14 gap-y-10 px-5 py-20 md:grid-cols-2">
          <div>
            <h2 className="text-3xl font-bold">
              Nothing gets lost in a tunnel
            </h2>
            <p className="mt-3 text-lg">
              Mobile connections break. The phone keeps every second until the
              server has confirmed it, and sends it later. One hour needs about
              half a megabyte.
            </p>
          </div>
          <div>
            <h2 className="text-3xl font-bold">
              Each person has another normal
            </h2>
            <p className="mt-3 text-lg">
              A day is only compared with your own last four weeks. Much less
              motion, a long time without any, or walking around at night: then
              you see a note.
            </p>
          </div>
          <div>
            <h2 className="text-3xl font-bold">Share it with your family</h2>
            <p className="mt-3 text-lg">
              A daughter can see that her father walked today. Only he can allow
              it, and both can end it at any time.
            </p>
          </div>
          <div>
            <h2 className="text-3xl font-bold">
              No place, no sound, no picture
            </h2>
            <p className="mt-3 text-lg">
              The app reads only the motion sensor. The motion is deleted after
              it was recognized, and only the activity and its time stay.
            </p>
          </div>
        </section>
        <footer className="mx-auto max-w-6xl px-5 pb-12">
          <p className="max-w-prose border-t border-line-strong pt-8 text-sm text-muted">
            A student project, not a medical device and not an emergency
            service. Training data: MotionSense by Mohammad Malekzadeh and
            others (MIT License).
          </p>
        </footer>
      </main>
    </div>
  );
}
