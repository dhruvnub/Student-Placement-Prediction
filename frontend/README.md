# Placement dashboard

The React source in `src/` builds into the root `ui.html` served by FastAPI. The production page includes its JavaScript, styles, and fonts. It calls the existing API on the same origin.

## Develop

Run FastAPI on port 8000 from the project root and run these commands from this directory:

```console
npm ci
npm run dev
```

Set `PLACEMENT_API_URL` before starting Vite to proxy requests to another FastAPI instance.

Run `npm run build` to regenerate the root `ui.html`. Keep the generated page with its source changes so FastAPI and Docker can serve it without a Node build step.

GSAP handles the opening sequence, chart bars, and scroll reveals. Lenis handles scrolling. Motion for React animates results and session history. The counter and scroll reveal adapt React Bits components by David Haz. See [the React Bits license](REACT-BITS-LICENSE.md). The design pass follows [Unslop by Damir Sokolovsky](https://heydamir.design/unslop), CC BY 4.0.
