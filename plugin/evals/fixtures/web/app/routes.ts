import { type RouteConfig, index, route } from "@react-router/dev/routes";

export default [
  index("routes/today.tsx"),
  route("archive", "routes/archive.tsx"),
] satisfies RouteConfig;
