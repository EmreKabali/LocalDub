import {createServer} from "node:http";
import {createReadStream} from "node:fs";
import {readFile, stat} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import {bundle} from "@remotion/bundler";
import {renderMedia, selectComposition} from "@remotion/renderer";

const [inputFile, propsFile, outputLocation] = process.argv.slice(2);
const props = JSON.parse(await readFile(propsFile, "utf8"));
const {size} = await stat(inputFile);
const server = createServer((request, response) => {
  if (request.url !== "/video.mp4") {
    response.writeHead(404).end();
    return;
  }
  const range = /^bytes=(\d+)-(\d*)$/.exec(request.headers.range || "");
  const start = range ? Number(range[1]) : 0;
  const end = range && range[2] ? Math.min(Number(range[2]), size - 1) : size - 1;
  if (start > end || start >= size) {
    response.writeHead(416, {"Content-Range": `bytes */${size}`}).end();
    return;
  }
  response.writeHead(range ? 206 : 200, {
    "Content-Type": "video/mp4", "Accept-Ranges": "bytes",
    "Access-Control-Allow-Origin": "*", "Content-Length": end - start + 1,
    ...(range ? {"Content-Range": `bytes ${start}-${end}/${size}`} : {}),
  });
  if (request.method === "HEAD") {
    response.end();
    return;
  }
  const stream = createReadStream(inputFile, {start, end});
  stream.on("error", () => response.destroy());
  response.on("close", () => stream.destroy());
  stream.pipe(response);
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
try {
  props.source = `http://127.0.0.1:${server.address().port}/video.mp4`;
  const serveUrl = await bundle({entryPoint: fileURLToPath(new URL("./index.jsx", import.meta.url))});
  const composition = await selectComposition({serveUrl, id: "SubtitledVideo", inputProps: props});
  await renderMedia({
    composition, serveUrl, inputProps: props, outputLocation, codec: "h264",
    pixelFormat: "yuv420p", crf: 18, concurrency: 1,
  });
} finally {
  server.closeAllConnections();
  await new Promise(resolve => server.close(resolve));
}
