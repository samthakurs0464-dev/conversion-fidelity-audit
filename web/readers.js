/* Local document readers. No document markup is attached to the live page. */
const MiB = 1024 * 1024;
const MAX_CONTENT = 8_000_000;
const MAX_TOKENS = 300_000;
const decoder = new TextDecoder('utf-8', {fatal: true});

function decode(data) {
  let text;
  try { text = decoder.decode(data); }
  catch { throw new Error('This text uses an unsupported encoding. Export as UTF-8 and try again.'); }
  if (text.includes('\0')) throw new Error('This document contains binary data where text was expected.');
  return text;
}

function parseXML(text) {
  text = text.replace(/<!DOCTYPE\s+html\s*>/gi, '');
  if (/<!\s*(?:DOCTYPE|ENTITY)\b/i.test(text)) throw new Error('Unsupported document declaration.');
  const xml = new DOMParser().parseFromString(text, 'application/xml');
  if (xml.querySelector('parsererror')) throw new Error('This document contains malformed XML.');
  return xml;
}

const crcTable = Uint32Array.from({length: 256}, (_, n) => {
  for (let i = 0; i < 8; i++) n = (n & 1) ? (n >>> 1) ^ 0xedb88320 : n >>> 1;
  return n >>> 0;
});

function crc32(bytes) {
  let n = 0xffffffff;
  for (const b of bytes) n = (n >>> 8) ^ crcTable[(n ^ b) & 255];
  return (n ^ 0xffffffff) >>> 0;
}

// Only read ordinary, single-volume stored/deflated members requested by a reader.
function openArchive(buffer) {
  const raw = new Uint8Array(buffer);
  const view = new DataView(buffer);
  const u16 = i => view.getUint16(i, true);
  const u32 = i => view.getUint32(i, true);
  const bad = () => { throw new Error('The file is damaged or uses an unsupported ZIP layout.'); };
  let end = raw.length - 22;
  const floor = Math.max(0, end - 65535);
  for (; end >= floor; end--) {
    if (u32(end) === 0x06054b50 && end + 22 + u16(end + 20) === raw.length) break;
  }
  if (end < floor || u16(end + 4) || u16(end + 6) || u16(end + 8) !== u16(end + 10)) bad();
  const count = u16(end + 10);
  let at = u32(end + 16);
  if (count > 10000 || at + u32(end + 12) !== end) bad();
  let remaining = 100 * MiB, total = 0;
  const entries = new Map();
  for (let n = 0; n < count; n++) {
    if (at + 46 > end || u32(at) !== 0x02014b50) bad();
    const length = u16(at + 28), size = u32(at + 24);
    total += size;
    if (total > 100 * MiB) throw new Error('Expanded archive exceeds 100 MiB.');
    if (u16(at + 8) & 1) throw new Error('Encrypted documents are unsupported.');
    const name = decode(raw.subarray(at + 46, at + 46 + length));
    if (entries.has(name)) bad();
    entries.set(name, {
      method: u16(at + 10), crc: u32(at + 16), compressed: u32(at + 20),
      size, local: u32(at + 42)
    });
    at += 46 + length + u16(at + 30) + u16(at + 32);
  }
  if (at !== end) bad();
  async function xml(name) {
    if (!entries.has(name)) throw new Error('A required document part is missing.');
    const {method, crc, compressed, size, local} = entries.get(name);
    if (size > 12 * MiB || size > remaining) throw new Error('The document exceeds the XML read limit.');
    remaining -= size;
    if (local + 30 > end || u32(local) !== 0x04034b50 || u16(local + 8) !== method) bad();
    const start = local + 30 + u16(local + 26) + u16(local + 28);
    if (start + compressed > end) bad();
    const data = raw.subarray(start, start + compressed);
    let result;
    if (method === 0) result = data;
    else if (method === 8) {
      let unzip;
      try { unzip = new DecompressionStream('deflate-raw'); }
      catch { throw new Error('Update your browser to open DOCX and EPUB archives, or use the Python tool.'); }
      const reader = new Blob([data]).stream().pipeThrough(unzip).getReader();
      result = new Uint8Array(size);
      let offset = 0;
      for (;;) {
        const {done, value} = await reader.read();
        if (done) break;
        if (offset + value.length > size) {
          await reader.cancel();
          bad();
        }
        result.set(value, offset);
        offset += value.length;
      }
      if (offset !== size) bad();
    } else bad();
    if (result.length !== size || crc32(result) !== crc) bad();
    return parseXML(decode(result));
  }
  return {xml, has: name => entries.has(name)};
}

function resolvePart(base, relative) {
  const decoded = decodeURIComponent(relative.split(/[?#]/)[0]);
  if (!decoded || /^[a-z][a-z0-9+.-]*:|^\/|\\|\0/i.test(decoded)) {
    throw new Error('Expected a local EPUB document part.');
  }
  const path = base ? base.split('/').slice(0, -1) : [];
  for (const part of decoded.split('/')) {
    if (part === '..') {
      if (!path.length) throw new Error('Invalid EPUB path.');
      path.pop();
    } else if (part && part !== '.') path.push(part);
  }
  return path.join('/');
}

function makeDoc(format, structured = true) {
  return {
    format, blocks: [], length: 0, warnings: new Set(), links: [], headings: [], notes: [],
    counts: structured ? {headings: 0, external_links: 0, tables: 0, note_refs: 0,
                          image_refs: 0, equations: 0} : {},
    add(label, text, level = 0) {
      const value = text.trim().replace(/\s+/gu, ' ');
      if (!value) return;
      this.length += value.length;
      if (this.length > MAX_CONTENT || this.blocks.length >= 100000) {
        throw new Error('Extracted text exceeds the block or character limit.');
      }
      this.blocks.push({label, value});
      if (level) {
        this.counts.headings++;
        this.headings.push({level, value});
      }
    },
    link(url) {
      if (/^(?:https?:\/\/|mailto:|\/\/)/i.test(url.trim())) {
        this.links.push(url.trim());
        this.counts.external_links++;
      }
    }
  };
}

const W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main';
const R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const M = 'http://schemas.openxmlformats.org/officeDocument/2006/math';
const A = 'http://schemas.openxmlformats.org/drawingml/2006/main';
const E = 'http://www.idpf.org/2007/ops';
const findAll = (node, ns, name) => Array.from(node.getElementsByTagNameNS(ns, name));
const first = (node, ns, name) => node.getElementsByTagNameNS(ns, name)[0];
const wordVal = node => node?.getAttributeNS(W, 'val') || '';
const ignoredWord = new Set(['del', 'moveFrom', 'txbxContent', 'pict']);

function wordText(root) {
  const parts = [];
  function collect(n) {
    if (n.namespaceURI === W) {
      if (ignoredWord.has(n.localName)) return;
      if (n.localName === 't') { parts.push(n.textContent); return; }
      if (['tab', 'br', 'cr', 'p'].includes(n.localName)) parts.push(' ');
    }
    for (const item of n.children) collect(item);
  }
  collect(root);
  return parts.join('').trim();
}

async function word(archive) {
  const doc = makeDoc('docx'), rels = new Map(), levels = new Map();
  const body = first(await archive.xml('word/document.xml'), W, 'body');
  if (!body) throw new Error('Word document body is missing.');
  if (archive.has('word/styles.xml')) {
    for (const s of findAll(await archive.xml('word/styles.xml'), W, 'style')) {
      const key = s.getAttributeNS(W, 'styleId');
      const name = wordVal(first(s, W, 'name')).match(/^heading\s*([1-9])$/i);
      const lv = wordVal(first(s, W, 'outlineLvl'));
      if (/^[0-8]$/.test(lv)) levels.set(key, Number(lv) + 1);
      else if (name) levels.set(key, Number(name[1]));
    }
  }
  const relPath = 'word/_rels/document.xml.rels';
  if (archive.has(relPath)) {
    for (const rel of (await archive.xml(relPath)).documentElement.children) {
      if (rel.getAttribute('TargetMode') === 'External' && rel.getAttribute('Type')?.endsWith('/hyperlink')) {
        rels.set(rel.getAttribute('Id'), rel.getAttribute('Target') || '');
      }
    }
  }
  let number = 0;
  const noteKeys = [];
  function walk(node) {
    const tag = node.localName;
    if (node.namespaceURI === W) {
      if (['txbxContent', 'pict', 'altChunk', 'instrText'].includes(tag)) {
        doc.warnings.add('Some Word content lies outside the supported checks, such as fields or text boxes.');
      }
      if (ignoredWord.has(tag)) return;
      if (tag === 'p') {
        const style = wordVal(first(node, W, 'pStyle'));
        const lv = wordVal(first(node, W, 'outlineLvl'));
        const level = /^[0-8]$/.test(lv) ? Number(lv) + 1 : lv === '9' ? 0 :
          levels.get(style) || Number(style.match(/^heading([1-9])$/i)?.[1] || 0);
        doc.add('Paragraph ' + (++number), wordText(node), level);
      } else if (tag === 'hyperlink' && node.hasAttributeNS(R, 'id')) {
        const target = rels.get(node.getAttributeNS(R, 'id'));
        if (target) doc.link(target);
        else doc.warnings.add('A Word link destination could not be resolved.');
      } else if (tag === 'tbl') doc.counts.tables++;
      else if (tag === 'footnoteReference' || tag === 'endnoteReference') {
        doc.counts.note_refs++;
        noteKeys.push(tag.replace('Reference', '') + '/' + node.getAttributeNS(W, 'id'));
      }
    } else if (node.namespaceURI === A && tag === 'blip') doc.counts.image_refs++;
    else if (node.namespaceURI === M && tag === 'oMath') doc.counts.equations++;
    for (const child of node.children) walk(child);
  }
  walk(body);
  if (noteKeys.length) {
    const bodies = new Map();
    for (const type of ['footnote', 'endnote']) {
      const file = 'word/' + type + 's.xml';
      if (archive.has(file)) {
        for (const n of findAll(await archive.xml(file), W, type)) {
          bodies.set(type + '/' + n.getAttributeNS(W, 'id'), wordText(n));
        }
      }
    }
    for (const key of noteKeys) {
      if (bodies.has(key)) doc.notes.push(bodies.get(key));
      else doc.warnings.add('A referenced note could not be read.');
    }
  }
  doc.warnings.add('DOCX uses main body paragraphs and tables. Headers, footers and tracked deletions are excluded.');
  return doc;
}

const blocks = new Set(('address article aside blockquote br caption dd details div dl dt figcaption figure ' +
  'footer form h1 h2 h3 h4 h5 h6 header hr li main ol p pre section summary table tbody td th thead tr ul').split(' '));
const excluded = new Set('head script style template nav noscript iframe svg'.split(' '));

function markup(root, doc, prefix, opts) {
  let text = [], number = 0, level = 0;
  function flush() {
    const s = text.join('').trim();
    if (s) doc.add(prefix + ' block ' + (++number), s, level);
    text = [];
  }
  function walk(n, noteParts = null) {
    if (n.nodeType === 3 || n.nodeType === 4) {
      (noteParts || text).push(n.nodeValue);
      return;
    }
    if (n.nodeType !== 1 && n.nodeType !== 11) return;
    const tag = n.localName?.toLowerCase();
    const role = n.getAttribute?.('role');
    const types = (n.getAttributeNS?.(E, 'type') || n.getAttribute?.('epub:type') || '').split(/\s+/);
    if (opts.ignoreTitle && doc.format === 'epub' && types.includes('titlepage')) {
      doc.warnings.add('An explicitly marked EPUB title page was skipped.');
      return;
    }
    if (tag === 'svg') doc.warnings.add('Inline SVG contents are excluded.');
    if (excluded.has(tag) || n.hasAttribute?.('hidden') || role === 'doc-backlink') return;
    if (tag === 'math') { doc.counts.equations++; return; }
    if (tag === 'a' && (role === 'doc-noteref' || types.includes('noteref'))) {
      doc.counts.note_refs++;
      return;
    }
    if (!noteParts && (['doc-footnote','doc-endnote'].includes(role) ||
        types.some(t => t === 'footnote' || t === 'endnote'))) {
      flush();
      const parts = [];
      for (const c of n.childNodes) walk(c, parts);
      doc.notes.push(parts.join('').trim());
      return;
    }
    const block = blocks.has(tag);
    if (noteParts) {
      if (block) noteParts.push(' ');
      for (const c of n.childNodes) walk(c, noteParts);
      if (block) noteParts.push(' ');
      return;
    }
    if (block) flush();
    const heading = /^h[1-6]$/.test(tag);
    if (heading) level = Number(tag[1]);
    if (tag === 'table') doc.counts.tables++;
    if (tag === 'img') doc.counts.image_refs++;
    if (tag === 'a') doc.link(n.getAttribute('href') || '');
    for (const c of n.childNodes) walk(c);
    if (block) flush();
    if (heading) level = 0;
  }
  walk(root);
  flush();
}

async function epub(archive, opts) {
  const doc = makeDoc('epub');
  if (archive.has('META-INF/encryption.xml')) throw new Error('EPUBs with encryption metadata are unsupported.');
  const container = await archive.xml('META-INF/container.xml');
  const roots = findAll(container, '*', 'rootfile');
  if (roots.length !== 1) throw new Error('Expected one EPUB package.');
  const opf = resolvePart('', roots[0].getAttribute('full-path') || '');
  const pkg = await archive.xml(opf);
  const manifest = first(pkg, '*', 'manifest'), spine = first(pkg, '*', 'spine');
  if (!manifest || !spine) throw new Error('Missing EPUB reading order or manifest.');
  const items = new Map();
  for (const entry of manifest.children) {
    if (entry.localName !== 'item') continue;
    const id = entry.getAttribute('id');
    if (!id || items.has(id)) throw new Error('Missing or duplicate EPUB item ID.');
    items.set(id, entry);
  }
  let number = 0;
  for (const entry of spine.children) {
    if (entry.localName !== 'itemref') continue;
    number++;
    const item = items.get(entry.getAttribute('idref'));
    if (!item) throw new Error('Broken EPUB reading order reference.');
    if (entry.getAttribute('linear') === 'no' || (item.getAttribute('properties') || '').split(/\s+/).includes('nav')) {
      doc.warnings.add('Skipped navigation or non-linear EPUB content.');
      continue;
    }
    if (item.getAttribute('media-type') !== 'application/xhtml+xml') {
      throw new Error('Expected XHTML chapters in this EPUB.');
    }
    const path = resolvePart(opf, item.getAttribute('href') || '');
    const body = first(await archive.xml(path), 'http://www.w3.org/1999/xhtml', 'body');
    if (!body) throw new Error('An EPUB chapter is missing its XHTML body.');
    markup(body, doc, 'Spine ' + number + ' ·', opts);
  }
  doc.warnings.add('EPUB uses linear XHTML in reading order. CSS and layout are excluded.');
  return doc;
}

// Template contents live in an inert document and are never mounted or rendered.
function inertHTML(text) {
  const template = document.createElement('template');
  template.innerHTML = text;
  return template.content;
}

function markdown(text) {
  const doc = makeDoc('md'), lines = text.split(/\r\n?|\n/), refs = new Map();
  delete doc.counts.equations;
  const destination = /^\s{0,3}\[([^^\]][^\]]*)\]:\s*<?([^\s>]+)>?/;
  for (const s of lines) {
    const m = s.match(destination);
    if (m) refs.set(m[1].toLowerCase(), m[2]);
  }
  function inline(value) {
    return value.split(/(\x60+[^\x60\n]*\x60+)/).map((s, i) => {
      if (i % 2) return s.replace(/^\x60+|\x60+$/g, '');
      return s.replace(/\[\^[^\]]+\]/g, () => { doc.counts.note_refs++; return ''; })
        .replace(/(!?)\[([^\]\n]*)\](?:\(([^)\s]*)(?:\s+"[^"]*")?\)|\[([^\]]*)\])/g,
          (_, image, label, url, ref) => {
            if (image) { doc.counts.image_refs++; return ''; }
            doc.link((url || refs.get((ref || label).toLowerCase()) || '').replace(/^<|>$/g, ''));
            return label;
          })
        .replace(/<(https?:\/\/[^>\s]+|mailto:[^>\s]+)>/g, (_, url) => { doc.link(url); return url; })
        .replace(/(\*{1,3}|~~)(?=\S)(.+?)\1/g, '$2')
        .replace(/(?<!\w)(_{1,3})(?=\S)(.+?)\1(?!\w)/g, '$2')
        .replace(/\\([\\*_{}\[\]()#+.!>\-])/g, '$1')
        .replace(/&(?:#\d+|#x[\da-f]+|[a-z]\w*);/gi, x => inertHTML(x).textContent);
    }).join('');
  }
  let fence = '', table = false;
  for (let i = 0; i < lines.length; i++) {
    const label = 'Line ' + (i + 1), next = lines[i + 1] || '';
    let line = lines[i], m, level = 0;
    if (fence) {
      if (line.trim().length >= fence.length && [...line.trim()].every(x => x === fence[0])) fence = '';
      else doc.add(label, line);
      continue;
    }
    if ((m = line.match(/^ {0,3}(\x60{3,}|~{3,})/))) { fence = m[1]; continue; }
    if ((m = line.match(/^\s{0,3}\[\^([^\]]+)\]:\s*(.*)$/))) { doc.notes.push(m[2]); continue; }
    if (destination.test(line)) continue;
    if (line.includes('|') && /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(next)) {
      doc.counts.tables++;
      table = true;
      i++;
    } else if (!line.includes('|')) table = false;
    if (table) {
      for (const cell of line.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/)) doc.add(label, inline(cell));
      continue;
    }
    line = line.replace(/^ {0,3}(?:>\s?)+/, '');
    if ((m = line.match(/^ {0,3}(#{1,6})\s+(.*)/))) {
      level = m[1].length;
      line = m[2].replace(/\s+#+\s*$/, '');
    } else if (line.trim() && /^ {0,3}(?:=+|-+)\s*$/.test(next)) {
      level = next.trim()[0] === '=' ? 1 : 2;
      i++;
    } else if (/^ {0,3}(?:-{3,}|_{3,}|\*{3,})\s*$/.test(line)) continue;
    else line = line.replace(/^\s*(?:[-+*]|\d+[.)])\s+/, '');
    doc.add(label, inline(line), level);
  }
  if (fence) doc.warnings.add('The final Markdown code block has no closing fence.');
  doc.warnings.add('Markdown is a subset. Nested markup, raw HTML and multiline notes can differ.');
  return doc;
}

const extensions = ['docx','epub','txt','md','markdown','htm','html'];
function extension(file) { return file.name.toLowerCase().split('.').pop(); }

async function readDocument(file, opts) {
  const type = extension(file);
  if (type === 'pdf') throw new Error('Use the Python tool with its PDF extra for text-layer PDFs.');
  if (!extensions.includes(type)) throw new Error('Choose DOCX, EPUB, Markdown, HTML or a plain text file.');
  const archive = type === 'docx' || type === 'epub';
  if (file.size > (archive ? 100 * MiB : MAX_CONTENT)) {
    throw new Error(archive ? 'Archive exceeds 100 MiB.' : 'Text or markup file exceeds 8 MB.');
  }
  const bytes = await file.arrayBuffer();
  if (archive) {
    const zip = openArchive(bytes);
    return type === 'docx' ? word(zip) : epub(zip, opts);
  }
  const text = decode(bytes);
  if (type === 'md' || type === 'markdown') return markdown(text);
  if (type === 'html' || type === 'htm') {
    const doc = makeDoc('html');
    // Parse inertly. A template omits the head/body wrappers, so strip head metadata first.
    const body = text.replace(/<head(?:\s[^>]*)?>[\s\S]*?<\/head\s*>/i, '');
    markup(inertHTML(body), doc, 'HTML', opts);
    doc.warnings.add('HTML checks ignore navigation, scripts, hidden elements and CSS styling.');
    return doc;
  }
  const doc = makeDoc('txt', false);
  text.split(/\r\n?|\n/).forEach((line, i) => doc.add('Line ' + (i + 1), line));
  doc.warnings.add('Plain text has no structural inventory.');
  return doc;
}
