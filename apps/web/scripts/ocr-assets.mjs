import { copyFileSync, mkdirSync } from "node:fs";
import { basename } from "node:path";

// Ship only the English reader. No CDN requests or image uploads.
mkdirSync("public/ocr", { recursive: true });
for (const file of [
  "tesseract.js/dist/worker.min.js",
  "tesseract.js-core/tesseract-core-lstm.wasm.js",
  "@tesseract.js-data/eng/4.0.0_best_int/eng.traineddata.gz",
]) copyFileSync("node_modules/" + file, "public/ocr/" + basename(file));
