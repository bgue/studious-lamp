// xray-classify apply, inspect and stats. Design: docs/design/classification-offline.md sections 4, 6 and 10. The caller passes the pieces it
// shares (`ctx`: the bundled library loader, the input-error class, the exit codes), so this file imports nothing from the main script.
// Privacy: a reviewer name in a decisions file is never copied anywhere (not into the merged package, not into the IFC, not into the
// summary); no key or token is read from flags. Files that are written are checked for secret-like fields first.
import { createHash } from 'node:crypto';
import * as fs from 'node:fs';
import { existsSync, readFileSync, realpathSync, renameSync, statSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { gunzipSync, gzipSync } from 'node:zlib';

export const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');
const real = (p) => (existsSync(p) ? realpathSync(p) : p);

export function readText(path, what, ctx) {
  const p = resolve(path);
  if (!existsSync(p) || !statSync(p).isFile()) throw ctx.bad(`cannot read ${what} ${path}`);
  let bytes = readFileSync(p);
  if (p.endsWith('.gz') || (bytes[0] === 0x1f && bytes[1] === 0x8b)) {
    try { bytes = gunzipSync(bytes); } catch { throw ctx.bad(`${path} is not a valid gzip file`); }
  }
  return { path: p, text: bytes.toString('utf8') };
}

export function readJson(path, what, ctx) {
  const r = readText(path, what, ctx);
  try { return { ...r, value: JSON.parse(r.text) }; } catch { throw ctx.bad(`${path} is not valid JSON`); }
}

export function writeOut(path, text, ctx, key) {
  if (key && text.includes(key)) throw ctx.bad('internal error: a key would appear in the output; nothing written');
  fs.mkdirSync(dirname(path), { recursive: true });
  const tmp = `${path}.tmp-${process.pid}`;
  writeFileSync(tmp, path.endsWith('.gz') ? gzipSync(text) : text);
  renameSync(tmp, path);
}

export const APPLY_HELP = `xray-classify apply: apply decisions to a review package and an IFC

Usage:
  xray-classify apply <decisions.xrd.json ...> [--to results.xrc.json] [--model model.ifc | --ifc a.ifc --ifc b.ifc]
                      [-o merged.xrc.json] [--write-ifc out.ifc] [--prefer decisions.xrd.json] [--schema FILE] [--force]

  --to FILE         the review package the decisions were made on (.xrc.json or .gz). Without it only the decided values are applied
  --model FILE      the IFC of the package (checks its sha256 and the elements' signatures, so changed elements are found as stale);
                    --ifc is the same and may repeat, for a package of several models
  -o FILE           the package with the decisions applied (a name ending .gz is gzipped)
  --write-ifc FILE  save the IFC with the XR_ sets and classification references (needs --model or --ifc; never the input file; with
                    several models FILE is a folder). Reviewer names are never written to the IFC
  --prefer FILE     the decisions file that wins where files disagree (otherwise such items are listed as conflicts and left undecided)
  --schema FILE     classification schema of the package (default: the shipped schema)
  --force           apply although a file's sha256 differs from the one the decisions or the package name (decisions are matched by GlobalId)
  --quiet           no messages on stderr

With neither -o nor --write-ifc nothing is written and only the report is shown.
Counts: applied (decisions that set a value), stale (the element changed since, or the package proposes something else now), unknown
(the element, facet or signature is not in the package or model), conflicts. Without --model, change of an element is not checked.
Exit codes: 0 done; 1 bad input (also a sha256 mismatch without --force).`;

export async function readModel(lib, file, ctx) {
  const name = basename(file);
  const p = resolve(file);
  if (!existsSync(p) || !statSync(p).isFile()) throw ctx.bad(`cannot read ${file}`);
  const bytes = new Uint8Array(readFileSync(p));
  const { convertIfcFiles } = await import(pathToFileURL(join(ctx.webRoot, 'tools', 'pack', 'convert.mjs')).href);
  let res;
  try { res = await convertIfcFiles([{ name, bytes }]); } catch (e) { throw ctx.bad(`cannot read ${name}: ${String(e?.message ?? e).split('\n')[0]}`); }
  const sc = res.sidecar;
  const elements = sc.elements.map((r, i) => lib.normaliseRecord(r, i));
  return { name, path: p, bytes, sha256: sha256(bytes), ifcSchema: res.files[0]?.schema ?? '', elements, storeys: sc.storeys ?? [], relations: lib.normaliseRelations(sc.relations), originShift: sc.originShift ?? [0, 0, 0] };
}

export async function applyCommand(args, io, ctx) {
  const say = (m) => { if (!args.quiet) io.err(`xray-classify: ${m}`); };
  if (args.help) { io.out(APPLY_HELP); return ctx.EXIT_OK; }
  if (args._.length === 0) throw ctx.bad('apply needs a decisions file: xray-classify apply decisions.xrd.json --to results.xrc.json');
  if (args['write-ifc'] !== undefined && !(args.model || args.ifc?.length)) throw ctx.bad('--write-ifc needs the IFC: add --model model.ifc');
  const lib = await ctx.loadLib();

  // decisions
  const xrds = args._.map((f) => {
    const r = readJson(f, 'decisions file', ctx);
    const parsed = lib.parseXrd(r.value);
    if (!parsed.file) throw ctx.bad(`${f}: ${parsed.errors.join(' ')}`);
    return { name: basename(f), path: r.path, sha256: sha256(r.text), file: parsed.file };
  });
  let prefer;
  if (args.prefer !== undefined) {
    prefer = xrds.findIndex((x) => x.path === resolve(args.prefer) || x.name === basename(args.prefer));
    if (prefer < 0) throw ctx.bad(`--prefer ${args.prefer} is not one of the decisions files`);
  }
  const merged = lib.mergeXrd(xrds.map((x) => x.file), prefer === undefined ? {} : { prefer });

  // schema
  let schema = lib.defaultSchema();
  if (args.schema) {
    const sp = readText(args.schema, 'schema', ctx);
    const parsed = lib.parseSchema(sp.text);
    if (!parsed.schema) throw ctx.bad(`${args.schema}: ${parsed.errors.join(' ')}`);
    schema = parsed.schema;
  }

  // models (the IFC files)
  const modelFiles = [...(args.model ? [args.model] : []), ...(args.ifc ?? [])];
  const models = [];
  for (const f of modelFiles) { say(`reading ${basename(f)}`); models.push(await readModel(lib, f, ctx)); }
  if (new Set(models.map((m) => m.name)).size !== models.length) throw ctx.bad('two IFC files have the same name; decisions are matched by file name');

  // the review package
  let pkg;
  let pkgHash = null;
  if (args.to) {
    const r = readJson(args.to, 'review package', ctx);
    const errs = lib.checkPackage(r.value);
    if (errs.length) throw ctx.bad(`${args.to}: ${errs.join(' ')}`);
    pkg = r.value;
    pkgHash = sha256(r.text);
    if (pkg.classificationSchema?.hash !== lib.schemaHash(schema) && !args.force) {
      throw ctx.bad(`the package was made with another classification schema (hash ${String(pkg.classificationSchema?.hash).slice(0, 12)}); pass --schema FILE, or --force`);
    }
  }

  // hashes (section 10): applying to a different file is refused unless forced
  const mismatches = [];
  for (const x of xrds) {
    const ref = x.file.package;
    if (pkgHash && ref.sha256 && ref.sha256 !== pkgHash) mismatches.push(`${x.name} was decided on another package than ${basename(args.to)}`);
    for (const m of models) {
      const named = [...(ref.models ?? []), ...(pkg?.models ?? [])].filter((r) => r.file === m.name);
      for (const n of named) if (n.sha256 !== m.sha256) mismatches.push(`${m.name} differs from the file that ${ref.models?.includes(n) ? x.name : basename(args.to)} names`);
    }
  }
  for (const m of models) if (pkg && !pkg.models.some((r) => r.file === m.name)) mismatches.push(`${m.name} is not a model of the package`);
  const uniq = [...new Set(mismatches)];
  if (uniq.length && !args.force) throw ctx.bad(`${uniq.join('; ')}. Use --force to apply by GlobalId anyway`);
  for (const u of uniq) io.err(`xray-classify: warning (--force): ${u}`);

  // the package to apply to
  if (!pkg) {
    if (!models.length && args['write-ifc'] === undefined && !args.out) say('no --to package and no model: only the report is made');
    pkg = lib.packageFromDecisions(merged.decisions, models.map((m) => ({ file: m.name, sha256: m.sha256, ifcSchema: m.ifcSchema, elements: m.elements.length })), {
      tool: 'xray-classify apply', classificationSchema: { title: schema.title, version: schema.version ?? '', hash: lib.schemaHash(schema) }, config: { hash: '' }, identity: { resolution: 0 },
    });
  }

  // signatures of the elements now: attributes, properties and storey are compared (geometry numbers are not computed here)
  let signatures;
  if (models.length) {
    signatures = new Map();
    for (const m of models) {
      const ctxSig = new lib.SignatureContext({ elements: m.elements, storeys: m.storeys, relations: m.relations, originShift: m.originShift });
      for (const e of m.elements) signatures.set(lib.elementSigKey(m.name, e.globalId), ctxSig.of(e));
    }
  }
  const outcome = lib.applyToPackage(pkg, merged.decisions, merged.conflicts, { ...(signatures ? { signatures } : {}), prior: xrds.map((x) => ({ file: x.name, sha256: x.sha256 })) });
  const r = outcome.report;
  say(`${r.decisions} decisions: ${r.applied} applied (${r.values} values), ${r.stale} stale, ${r.unknown} unknown, ${r.conflicts} conflicts`);
  for (const c of merged.conflicts.slice(0, 10)) io.err(`xray-classify: conflict: ${c.file} ${c.globalId} ${c.facet} (decisions differ between files; use --prefer)`);

  const outputs = [];
  if (args.out) {
    const out = resolve(args.out);
    if (args.to && real(out) === real(resolve(args.to))) throw ctx.bad('the output file is the input package; choose another -o');
    const text = lib.serializePackage(outcome.package);
    if (lib.findSecrets(outcome.package).length) throw ctx.bad('internal error: a secret-like field would appear in the package; nothing written');
    writeOut(out, text, ctx, process.env.XRAY_JEV_KEY || null);
    outputs.push(out);
    say(`wrote ${out}`);
  }

  if (args['write-ifc'] !== undefined) {
    const target = resolve(args['write-ifc']);
    for (const m of models) if (real(target) === real(m.path)) throw ctx.bad('--write-ifc would overwrite the input IFC; choose another file');
    const defs = lib.facetDefs(schema);
    const results = [];
    const facets = new Map();
    const byGid = new Map(outcome.package.elements.map((e) => [lib.elementSigKey(e.file, e.globalId), e]));
    for (const m of models) {
      for (const e of m.elements) {
        const pe = byGid.get(lib.elementSigKey(m.name, e.globalId));
        if (!pe) continue;
        const dr = lib.disciplineResult(pe, schema);
        if (dr) results.push({ ...dr, id: e.globalId });
        const sets = lib.facetSets(pe, defs);
        const flat = { ...lib.facetSetProperties(sets.facets), ...lib.concreteSetProperties(sets.concrete) };
        if (Object.keys(flat).length) facets.set(e.globalId, flat);
      }
    }
    const options = { ...lib.DEFAULT_SAVE_OPTIONS, includeReviewers: false, includeFacets: true, toolVersion: ctx.tool };
    const sources = [];
    for (const m of models) {
      const blob = new Blob([m.bytes]);
      const s = await lib.scanStep(blob);
      sources.push({ fileName: m.name, schema: s.schema, maxExpressId: s.maxExpressId, ownerHistoryId: s.ownerHistoryId, classifications: s.classifications, blockBase: s.block?.base ?? null, blob });
    }
    const elements = models.flatMap((m) => m.elements);
    const plans = lib.planOf({ model: { elements }, sources, results, schema, options, facets });
    const jobs = plans.map((p) => ({ plan: p, blob: sources.find((s) => s.fileName === p.fileName).blob }));
    const saved = await lib.runSave(jobs, schema, options);
    if (saved.length > 1) fs.mkdirSync(target, { recursive: true });
    for (const f of saved) {
      const path = saved.length > 1 ? join(target, f.outName) : target;
      if (models.some((m) => real(path) === real(m.path))) throw ctx.bad('--write-ifc would overwrite the input IFC; choose another file');
      fs.mkdirSync(dirname(path), { recursive: true });
      const tmp = `${path}.tmp-${process.pid}`;
      writeFileSync(tmp, new Uint8Array(await new Blob(f.parts).arrayBuffer()));
      renameSync(tmp, path);
      outputs.push(path);
      say(`wrote ${path} (${f.elements} elements with data)`);
    }
  }

  io.out(JSON.stringify({
    schema: 'xray-classify-apply/1',
    decisionFiles: xrds.map((x) => ({ file: x.name, decisions: x.file.decisions.length })),
    package: args.to ? basename(args.to) : null,
    models: models.map((m) => m.name),
    outputs,
    decisions: r.decisions, applied: r.applied, values: r.values, stale: r.stale, unknown: r.unknown, conflicts: r.conflicts, unchecked: r.unchecked, flagged: r.flagged,
    staleItems: r.staleItems, unknownItems: r.unknownItems,
    conflictItems: merged.conflicts.map((c) => ({ file: c.file, globalId: c.globalId, facet: c.facet, scope: c.scope })),
  }, null, 2));
  return ctx.EXIT_OK;
}

// ---------------------------------------------------------------- inspect

export const INSPECT_HELP = `xray-classify inspect <results.xrc.json>
  Counts by facet and code, the share that needs review, sources, provider, model files with their sha256 and the schema.`;

export async function inspectCommand(args, io, ctx) {
  if (args.help) { io.out(INSPECT_HELP); return ctx.EXIT_OK; }
  if (args._.length !== 1) throw ctx.bad('inspect needs one package: xray-classify inspect results.xrc.json');
  const lib = await ctx.loadLib();
  const r = readJson(args._[0], 'review package', ctx);
  const errs = lib.checkPackage(r.value);
  if (errs.length) throw ctx.bad(`${args._[0]}: ${errs.join(' ')}`);
  const pkg = r.value;
  const facets = {};
  const sources = {};
  let flagged = 0;
  for (const e of pkg.elements) {
    for (const [name, v] of Object.entries(e.facets)) {
      const f = (facets[name] ??= { elements: 0, needsReview: 0, codes: {} });
      f.elements++;
      if (v.needsReview) f.needsReview++;
      f.codes[v.code] = (f.codes[v.code] ?? 0) + 1;
      sources[v.source] = (sources[v.source] ?? 0) + 1;
      if (v.flag) flagged++;
    }
  }
  const sort = (o) => Object.fromEntries(Object.entries(o).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
  const out = {
    schema: 'xray-classify-inspect/1',
    package: { schema: pkg.schema, tool: pkg.tool, created: pkg.created ?? null, sha256: sha256(r.text) },
    models: pkg.models.map((m) => ({ file: m.file, sha256: m.sha256, ifcSchema: m.ifcSchema, elements: m.elements })),
    provider: pkg.provider,
    classificationSchema: pkg.classificationSchema,
    prior: pkg.prior,
    elements: pkg.elements.length,
    signatures: pkg.signatures.length,
    needsReview: pkg.stats?.needsReview ?? 0,
    needsReviewShare: pkg.elements.length ? Math.round(((pkg.stats?.needsReview ?? 0) / pkg.elements.length) * 1000) / 1000 : 0,
    flagged,
    sources: sort(sources),
    facets: sort(Object.fromEntries(Object.entries(facets).map(([k, f]) => [k, { ...f, codes: sort(f.codes) }]))),
  };
  io.out(JSON.stringify(out, null, 2));
  return ctx.EXIT_OK;
}

// ---------------------------------------------------------------- stats

export const STATS_HELP = `xray-classify stats <results.xrc.json> --truth truth.json
  Accuracy of the Discipline, sub-discipline and division of the package against a truth file (xray-truth/1, see tools/classify-truth.mjs).
  A value counts as right when it equals the truth or one of its "alt" alternatives.`;

export async function statsCommand(args, io, ctx) {
  if (args.help) { io.out(STATS_HELP); return ctx.EXIT_OK; }
  if (args._.length !== 1 || !args.truth) throw ctx.bad('stats needs a package and a truth file: xray-classify stats results.xrc.json --truth truth.json');
  const lib = await ctx.loadLib();
  const pkg = readJson(args._[0], 'review package', ctx).value;
  const errs = lib.checkPackage(pkg);
  if (errs.length) throw ctx.bad(`${args._[0]}: ${errs.join(' ')}`);
  const truth = readJson(args.truth, 'truth file', ctx).value;
  const t = await import(pathToFileURL(join(ctx.webRoot, 'tools', 'classify-truth-lib.mjs')).href);
  const schemaCodes = lib.defaultSchema();
  const v = t.validateTruth(truth, schemaCodes);
  if (v.errors.length) throw ctx.bad(`${args.truth}: ${v.errors.slice(0, 5).join(' ')}`);
  const names = lib.propertyNames ? lib.propertyNames(schemaCodes) : { subDiscipline: 'SubDiscipline', masterformatDivision: 'MasterFormatDivision' };
  const tally = { discipline: [0, 0], subDiscipline: [0, 0], division: [0, 0] };
  const ok = (want, alt, got) => got === want || (alt ?? []).includes(got);
  let matched = 0;
  const by = new Map(pkg.elements.map((e) => [e.globalId, e]));
  for (const [gid, tr] of Object.entries(truth.elements)) {
    const d = by.get(gid)?.facets.Discipline;
    if (!d) continue;
    matched++;
    const alt = tr.alt ?? {};
    tally.discipline[1]++; if (ok(tr.discipline, alt.discipline, d.code)) tally.discipline[0]++;
    if (tr.subDiscipline !== undefined) { tally.subDiscipline[1]++; if (ok(tr.subDiscipline, alt.subDiscipline, d.fields[names.subDiscipline])) tally.subDiscipline[0]++; }
    if (tr.division !== undefined) { tally.division[1]++; if (ok(tr.division, alt.division, d.fields[names.masterformatDivision])) tally.division[0]++; }
  }
  const acc = ([a, n]) => ({ right: a, of: n, accuracy: n ? Math.round((a / n) * 1000) / 1000 : null });
  io.out(JSON.stringify({
    schema: 'xray-classify-stats/1', truthEntries: v.entries, matched, withoutElement: v.entries - matched,
    discipline: acc(tally.discipline), subDiscipline: acc(tally.subDiscipline), division: acc(tally.division),
  }, null, 2));
  return ctx.EXIT_OK;
}
