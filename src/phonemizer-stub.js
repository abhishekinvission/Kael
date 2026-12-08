// Stand-in for the `phonemizer` package (eSpeak NG, GPL-3.0) so it is not shipped with KAEL.
// KAEL phonemizes with src/g2p.js (misaki lexicon, Apache-2.0) and calls Kokoro's generate_from_ids directly.
export async function phonemize() { throw new Error('eSpeak phonemizer is not included in KAEL; use src/g2p.js'); }
export default { phonemize };
