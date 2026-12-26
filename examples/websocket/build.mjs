import { build } from "esbuild";
import { readFileSync, writeFileSync } from "node:fs";
const result = await build({
  entryPoints: ["app.jsx"],
  bundle: true,
  write: false,
  format: "iife",
  jsx: "automatic",
  minify: true,
  legalComments: "inline",
  define: { "process.env.NODE_ENV": '"production"' },
});
const css = readFileSync("theme.css", "utf8");
const licenses = [
  ...["LICENSE", "LICENSE-MIT", "LICENSE-APACHE"].map((file) => readFileSync(`../../${file}`, "utf8")),
  ...["react", "react-dom", "scheduler", "@msgpack/msgpack"].map((name) => {
    const path = `node_modules/${name}`;
    const { version, license } = JSON.parse(readFileSync(`${path}/package.json`, "utf8"));
    return `${name} ${version} (${license})\n${readFileSync(`${path}/LICENSE`, "utf8")}`;
  }),
].join("\n\n");
writeFileSync(
  "index.html",
  `<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src ws://127.0.0.1:*"><title>FastInvoke · Prüfstand</title><style>${css}</style><body><div id="root"></div><script>/*${licenses.replaceAll("*/", "* /").replaceAll(/<\/script/gi, "<\\/script")}*/\n${result.outputFiles[0].text.replaceAll(/<\/script/gi, "<\\/script")}</script></body></html>`,
);
