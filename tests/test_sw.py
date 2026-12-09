import json
import shutil
import subprocess
from pathlib import Path

import pytest

SW = Path(__file__).resolve().parent.parent / "static" / "sw.js"

HARNESS = """
const handlers = {};
global.self = { addEventListener: (n, f) => { handlers[n] = f; }, skipWaiting() {}, clients: { claim() {} } };
global.caches = { match: async () => undefined, open: async () => ({ put() {}, addAll: async () => {} }) };
global.fetch = async () => ({ ok: true, clone() { return this; } });
require(process.argv[1]);
const out = {};
for (const url of JSON.parse(process.argv[2])) {
  let responded = false;
  handlers.fetch({ request: { url, method: 'GET' }, respondWith: () => { responded = true; } });
  out[url] = responded;
}
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_service_worker_leaves_frames_and_video_to_the_browser():
    urls = ["http://x/frames/abc/swing.mp4", "http://x/frames/abc/frame_000.jpg", "http://x/static/index.html"]
    out = subprocess.run(["node", "-e", HARNESS, str(SW), json.dumps(urls)],
                         capture_output=True, text=True, check=True).stdout
    responded = json.loads(out)
    assert responded["http://x/frames/abc/swing.mp4"] is False      # Safari seeks video only without a SW in the way
    assert responded["http://x/frames/abc/frame_000.jpg"] is False
    assert responded["http://x/static/index.html"] is True
