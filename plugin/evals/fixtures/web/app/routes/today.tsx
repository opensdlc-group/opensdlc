import type { Route } from "./+types/today";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "New React Router App" },
    { name: "description", content: "Welcome to React Router!" },
  ];
}

export default function Today() {
  return (
    <main>
      <h1>Today</h1>
      <p>Nothing due today.</p>
    </main>
  );
}
