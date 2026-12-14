// Usage: node roundtrip.mjs <dir>  -> parse, write, re-parse; compare
import fs from 'node:fs'; import path from 'node:path';
import { Parser } from '@etothepii/satisfactory-file-parser';
const dir = process.argv[2];
const sbp = fs.readFileSync(path.join(dir, 'bp.sbp')), cfg = fs.readFileSync(path.join(dir, 'bp.sbpcfg'));
const bp = Parser.ParseBlueprintFiles('x', new Uint8Array(sbp).buffer, new Uint8Array(cfg).buffer);
let head, chunks = [];
const s = Parser.WriteBlueprintFiles(bp, h => { head = h; }, c => { chunks.push(c); });
const outSbp = Buffer.concat([Buffer.from(head), ...chunks.map(c => Buffer.from(c))]);
const outCfg = Buffer.from(s.configFileBinary);
const bp2 = Parser.ParseBlueprintFiles('x', new Uint8Array(outSbp).buffer, new Uint8Array(outCfg).buffer);
const j = o => JSON.stringify(o, (k, v) => typeof v === 'bigint' ? v.toString() : v);
console.log(path.basename(dir), 'cfgBytesEqual=' + outCfg.equals(cfg), 'sbpSize', sbp.length, '->', outSbp.length, 'reparsedEqual=' + (j(bp2.objects) === j(bp.objects) && j(bp2.header) === j(bp.header)));
