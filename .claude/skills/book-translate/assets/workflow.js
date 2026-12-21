export const meta = {
  name: 'book-translate',
  description: 'Translate a book: per-chapter prep, book glossary merge, then per-assignment draft -> revise -> diff-aware source check',
  phases: [
    { title: 'Prep', detail: 'one agent per chapter: summary, chapter style, glossary candidates' },
    { title: 'Glossary', detail: 'merge candidates into the one book glossary' },
    { title: 'Draft', detail: 'Sonnet first draft per assignment', model: 'sonnet' },
    { title: 'Revise', detail: 'one revision pass per assignment' },
    { title: 'Check', detail: 'diff-aware source check per assignment' },
  ],
}
// args: { work: "C:/.../<work dir>/", briefs: "C:/.../book-translate/briefs/",
//         chapters: ["ch01", ...], assign: [{ ch: "ch01", k: 0 }, ...], skipPrep?: true }
const W = args.work, B = args.briefs
const R = { type: 'object', properties: { ok: { type: 'boolean' }, count: { type: 'integer' }, note: { type: 'string' } }, required: ['ok', 'count', 'note'] }
const brief = (name, vars) => `Work in ${W}. Read ${B}COMMON.md and ${B}${name} and follow them exactly. ${vars}
Return ok=true only if your output file(s) were written and validated as the brief requires; count = units (or terms/issues) written; note = at most 3 short lines (no translated text).`

let prep = [], gl = null
if (!args.skipPrep) {
  phase('Prep')
  prep = await parallel(args.chapters.map(ch => () =>
    agent(brief('prep.md', `<ch> = ${ch}.`), { label: `prep:${ch}`, phase: 'Prep', schema: R })))
  log(`prep done: ${prep.filter(r => r && r.ok).length}/${args.chapters.length} ok`)
  phase('Glossary')
  gl = await agent(brief('glossary_merge.md', `Chapters: ${args.chapters.join(', ')} (their candidates are data/<ch>.terms.json; skip any that is missing and say so in note).`),
    { label: 'glossary-merge', phase: 'Glossary', schema: R })
  log(`glossary: ${gl ? gl.note : 'FAILED'}`)
}

const out = await pipeline(args.assign,
  a => agent(brief('draft.md', `<ch> = ${a.ch}, <k> = ${a.k}.`), { label: `draft:${a.ch}_${a.k}`, phase: 'Draft', model: 'sonnet', schema: R }),
  (d, a) => agent(brief('revise.md', `<ch> = ${a.ch}, <k> = ${a.k}.`), { label: `revise:${a.ch}_${a.k}`, phase: 'Revise', schema: R }).then(r => ({ d, r })),
  (dr, a) => agent(brief('check.md', `<ch> = ${a.ch}, <k> = ${a.k}.`), { label: `check:${a.ch}_${a.k}`, phase: 'Check', schema: R }).then(c => ({ ch: a.ch, k: a.k, draft: dr.d, revise: dr.r, check: c })),
)
return { prep: prep.map((p, i) => ({ ch: args.chapters[i], ...(p || { ok: false, note: 'agent failed' }) })), glossary: gl, assign: args.assign.map((a, i) => out[i] || { ch: a.ch, k: a.k, failed: true }) }
