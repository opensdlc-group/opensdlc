# tasks

A task list in the browser, built with React Router in framework mode.

## Commands
- Build: `npm run build` (healthy: ends with "built in")
- Test: `npm test` (healthy: every test passes)
- Lint: `npm run lint` (healthy: no output after the type generation lines)

## How work flows here
Work moves through `changes/<id>/`: `intent.md` → `spec.md` → `plan.md` → code. Start implementation only from an accepted `plan.md`, and update `plan.md` in the same commit when the code departs from it.

## Architecture
- `app/routes.ts`: lists the routes.
- `app/root.tsx`: the document shell every page renders inside.
- `app/routes/`: one module per page.
- React Router's documentation ships in `node_modules/react-router/docs`.
