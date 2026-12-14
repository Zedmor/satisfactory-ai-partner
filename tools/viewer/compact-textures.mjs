// Optional one-time terrain cache after fetch_tiles.py. Original imagery remains
// available for full detail. No conversion runs on the save watcher's hot path.
import { execFileSync } from 'node:child_process';
import { renameSync, rmSync, statSync } from 'node:fs';
import { join } from 'node:path';

const dir = process.argv[2];
if (!dir) throw new Error('Usage: node compact-textures.mjs <viewer-run-directory>');
for (const area of ['world', 'base']) {
  const src = join(dir, 'tex-' + area + '.jpg');
  const dst = join(dir, 'tex-' + area + '-2048.jpg');
  const input = statSync(src, {throwIfNoEntry:false});
  if (!input || statSync(dst,{throwIfNoEntry:false})?.mtimeMs >= input.mtimeMs) continue;
  const tmp = dst + '.' + process.pid + '.jpg';
  try {
    execFileSync('ffmpeg', ['-nostdin', '-loglevel', 'error', '-threads', '1', '-i', src,
      '-filter_threads', '1', '-vf', 'scale=2048:2048:force_original_aspect_ratio=decrease',
      '-threads', '1', '-q:v', '4', tmp], {stdio:'inherit'});
    const current = statSync(src);
    if (current.ino !== input.ino || current.mtimeMs !== input.mtimeMs) throw new Error('Terrain changed while caching');
    renameSync(tmp,dst);
  } finally {
    rmSync(tmp, {force:true});
  }
}
