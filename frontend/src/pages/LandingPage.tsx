import { useState } from "react";
import { Link } from "react-router-dom";
import { Brand } from "../components/Brand";
import { buttonClass, cx } from "../components/ui";
import { useAuth } from "../lib/auth";

const features = [
  {
    title: "Photos and videos",
    text: "Every face is found and checked on its own. In a video you see the result over time.",
  },
  {
    title: "It shows where it looked",
    text: "A heatmap marks the areas that made the model suspicious, so you can judge for yourself.",
  },
  {
    title: "It says when it is not certain",
    text: 'If the evidence is weak you get "Not certain" and not a guess. The test results are public in the app.',
  },
  {
    title: "Your files stay yours",
    text: "Only you can open them, not even an administrator. They are deleted after 30 days or when you say so.",
  },
];

export function LandingPage() {
  const { user } = useAuth();
  const [split, setSplit] = useState(50);
  return (
    <div>
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-5 sm:px-6">
        <Brand />
        <nav className="flex items-center gap-2">
          {user ? (
            <Link to="/app" className={buttonClass()}>
              Open dashboard
            </Link>
          ) : (
            <>
              <Link to="/login" className={buttonClass("ghost")}>
                Sign in
              </Link>
              <Link
                to="/register"
                className={cx(buttonClass(), "max-sm:hidden")}
              >
                Create account
              </Link>
            </>
          )}
        </nav>
      </header>
      <main className="mx-auto max-w-6xl px-4 sm:px-6">
        <section className="grid items-center gap-12 pb-20 pt-8 md:grid-cols-[1.1fr_1fr]">
          <div>
            <h1 className="text-5xl font-bold leading-[1.05] tracking-tight sm:text-6xl">
              Is this face real?
            </h1>
            <p className="mt-5 max-w-md text-lg text-muted">
              Upload a photo or a short video. TruthLens looks for traces of
              swapped and generated faces and tells you how certain it is.
            </p>
            <Link
              to={user ? "/app/check" : "/register"}
              className={cx(buttonClass(), "mt-8 h-12 px-6 text-base")}
            >
              Check a photo
            </Link>
          </div>
          <figure>
            <div className="relative aspect-square overflow-hidden rounded-3xl">
              <img
                src="/demo-face.jpg"
                alt="Face of a person who does not exist"
                className="absolute size-full"
              />
              <img
                src="/demo-heatmap.jpg"
                alt="The same face with the areas the model looked at"
                className="absolute size-full"
                style={{ clipPath: `inset(0 0 0 ${split}%)` }}
              />
              <div
                className="absolute inset-y-0 w-1 -translate-x-1/2 bg-white"
                style={{ left: `${split}%` }}
              />
              <input
                type="range"
                min={0}
                max={100}
                value={split}
                aria-label="Compare the photo with the heatmap"
                onChange={(e) => setSplit(Number(e.target.value))}
                className="absolute inset-0 size-full cursor-ew-resize opacity-0"
              />
            </div>
            <figcaption className="mt-3 text-sm text-muted">
              This person does not exist. Move the line to see where the model
              looked.
            </figcaption>
          </figure>
        </section>
        <section className="grid gap-x-12 gap-y-10 border-t border-line py-16 sm:grid-cols-2">
          {features.map((feature) => (
            <div key={feature.title}>
              <h2 className="text-xl font-bold">{feature.title}</h2>
              <p className="mt-2 max-w-md text-muted">{feature.text}</p>
            </div>
          ))}
        </section>
      </main>
      <footer className="mx-auto max-w-6xl px-4 pb-8 text-sm text-muted sm:px-6">
        Student project. A result is a hint, not proof, and must not be used to
        accuse someone.
      </footer>
    </div>
  );
}
