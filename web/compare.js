/* Text evidence uses offsets into extracted text so punctuation stays readable. */
const wordPattern = /\p{Script=Han}|(?:(?!\p{Script=Han})[\p{L}\p{M}\p{N}_])+|[^\s]/gu;
function* words(text, options) {
  for (const m of text.matchAll(wordPattern)) {
    if (options.ignorePunct && /^\p{P}$/u.test(m[0]) && m[0] !== '_') continue;
    const word = m[0].normalize('NFC');
    yield [options.ignoreCase ? word.toLowerCase() : word, m.index, m.index + m[0].length];
  }
}

function stream(doc, options) {
  const terms = [], starts = [], ends = [], labels = [], segments = [];
  let offset = 0;
  for (const block of doc.blocks) {
    segments.push(block.value);
    for (const [word, start, stop] of words(block.value, options)) {
      if (terms.length >= MAX_TOKENS) throw new Error('This document exceeds 300,000 tokens.');
      terms.push(word);
      starts.push(offset + start);
      ends.push(offset + stop);
      labels.push(block.label);
    }
    offset += block.value.length + 1;
  }
  if (!terms.length) throw new Error('No supported body text found. Check both files and comparison options.');
  return {terms, starts, ends, labels, text: segments.join('\n')};
}

function orderedWindows(a, b) {
  const width = 8;
  if (a.length * b.length <= 350000) return [];
  const windows = new Map(), hits = new Map(), tails = [], chain = [];
  const key = (array, index) => array.slice(index, index + width).join('\0');
  for (let i = 0; i + width <= a.length; i += width) {
    const k = key(a, i);
    windows.set(k, windows.has(k) ? -1 : i);
  }
  for (let j = 0; j + width <= b.length; j++) {
    const i = windows.get(key(b, j));
    if (i >= 0) hits.set(i, hits.has(i) ? -1 : j);
  }
  for (const [i, j] of Array.from(hits).sort((x, y) => x[0] - y[0])) {
    if (j < 0) continue;
    let l = 0, r = tails.length;
    while (l < r) {
      const mid = (l + r) >>> 1;
      if (tails[mid] < j) l = mid + 1;
      else r = mid;
    }
    tails[l] = j;
    chain[l] = {i, j, prev: chain[l - 1]};
  }
  const result = [];
  for (let item = chain.at(-1); item; item = item.prev) result.push([item.i, item.j]);
  let last = -width;
  return result.reverse().filter(pair => {
    if (pair[1] < last + width) return false;
    last = pair[1];
    return true;
  });
}

// Use exact local longest-common-subsequence edits inside small gaps only.
function edits(a, b, aLabels = [], bLabels = []) {
  let i = 0, j = 0, budget = 4000000;
  const results = [];
  while (i < a.length && j < b.length && a[i] === b[j]) { i++; j++; }
  if (i === a.length && j === b.length) return results;
  const anchors = orderedWindows(a.slice(i), b.slice(j)).map(([x,y]) => [x+i,y+j]);
  anchors.push([a.length, b.length]);
  for (const [x, y] of anchors) {
    let p = x, q = y;
    while (i < p && j < q && a[i] === b[j]) { i++; j++; }
    while (i < p && j < q && a[p-1] === b[q-1]) { p--; q--; }
    const u = p-i, v = q-j, cost = u*v;
    if (u || v) {
      if (!u || !v || cost > Math.min(budget, 350000)) {
        results.push([i,p,j,q,Boolean(cost)]);
      } else {
        budget -= cost;
        const cols = v+1, dp = new Uint32Array((u+1)*cols);
        for (let l = u-1; l >= 0; l--) {
          for (let r = v-1; r >= 0; r--) {
            const k = l*cols+r;
            dp[k] = a[i+l] === b[j+r] ? 1+dp[k+cols+1] : Math.max(dp[k+cols], dp[k+1]);
          }
        }
        let l = 0, r = 0;
        while (l < u || r < v) {
          if (l < u && r < v && a[i+l] === b[j+r]) { l++; r++; continue; }
          const l0 = l, r0 = r;
          while (l < u || r < v) {
            if (l < u && r < v && a[i+l] === b[j+r]) break;
            const k = l*cols+r;
            if (l < u && (r === v || dp[k+cols] >= dp[k+1])) l++;
            else r++;
          }
          results.push([i+l0,i+l,j+r0,j+r,false]);
        }
      }
    }
    i = x+8;
    j = y+8;
  }
  // Equivalent alignments can split two successive sentences with the same opening.
  // Move a gap only over matching context and never across another finding.
  results.forEach((part, k) => {
    const [l,p,r,q] = part;
    if (l !== p && r !== q) return;
    const [tokens, start, stop, labels] = l < p ? [a,l,p,aLabels] : [b,r,q,bLabels];
    const edge = x => x === 0 || x === tokens.length || labels[x-1] !== labels[x];
    const sentence = x => edge(x) || /^[.!?。！？।]$/u.test(tokens[x-1]);
    function rank(d) {
      if (edge(start+d) && edge(stop+d)) return 2;
      return Number(sentence(start+d) && sentence(stop+d));
    }
    let best = 0, score = rank(0);
    if (score === 2) return;
    const prev = results[k-1], next = results[k+1];
    for (const direction of [-1,1]) {
      for (let distance = 1; distance <= 256; distance++) {
        const d = direction*distance;
        if (direction < 0) {
          if (l+d < (prev?.[1] ?? 0) || r+d < (prev?.[3] ?? 0) || a[p+d] !== b[q+d]) break;
        } else if (p+d > (next?.[0] ?? a.length) || q+d > (next?.[2] ?? b.length)
                   || a[l+d-1] !== b[r+d-1]) break;
        const candidate = rank(d);
        if (candidate > score || (candidate === score && distance < Math.abs(best))) {
          best = d;
          score = candidate;
        }
        if (candidate === 2) break;
      }
    }
    for (let t = 0; t < 4; t++) part[t] += best;
  });
  return results;
}

function evidence(s, start, end) {
  const n = s.terms.length;
  const head = start < n ? s.starts[start] : s.text.length;
  const tail = start === end ? head : s.ends[end-1];
  const first = s.labels[start], last = s.labels[end-1];
  const location = start === end ? '' : first === last ? first : first + ' – ' + last;
  const beforeIndex = Math.max(0, start-10), afterIndex = Math.min(n-1, end+9);
  const clipped = end-start > 60 || tail-head > 600;
  return {
    start, end, location,
    before: (beforeIndex > 0 ? '… ' : '') + s.text.slice(Math.max(head-150, s.starts[beforeIndex]), head),
    excerpt: s.text.slice(head, Math.min(tail, head+600, s.ends[Math.min(n-1,start+59)])) + (clipped ? ' …' : ''),
    after: s.text.slice(tail, Math.min(tail+150, s.ends[afterIndex])) + (afterIndex < n-1 ? ' …' : '')
  };
}

const featureNames = {
  headings:'Headings', image_refs:'Image references', external_links:'External links',
  note_refs:'Note references', tables:'Tables', equations:'Equations', note_bodies:'Note text'
};

function structures(a,b,opts) {
  const common = Object.keys(a.counts).filter(key => key in b.counts);
  const counts = common.map(key => ({key, source:a.counts[key], output:b.counts[key]}));
  const changes = [];
  if (!common.length) return {counts, changes};
  const norm = value => Array.from(words(value, opts), w => w[0]).join(' ');
  const views = {
    headings: d => d.headings.map(h => 'H' + h.level + ' · ' + norm(h.value)),
    external_links: d => d.links,
    note_bodies: d => d.notes.map(norm)
  };
  for (const {key,source,output} of counts) {
    if (source !== output) changes.push({key, label:featureNames[key] + ' · count', source, output});
  }
  for (const [key, get] of Object.entries(views)) {
    const left = get(a), right = get(b);
    let i = 0;
    while (i < left.length && i < right.length && left[i] === right[i]) i++;
    if (i < left.length || i < right.length) {
      changes.push({key, label:featureNames[key] + ' · first difference at item ' + (i+1),
        item:i+1, source:left[i]?.slice(0,500) ?? null, output:right[i]?.slice(0,500) ?? null});
    }
  }
  return {counts, changes};
}

function compareDocuments(source, output, options) {
  const a = stream(source, options), b = stream(output, options);
  const balance = new Map();
  for (const t of a.terms) balance.set(t, (balance.get(t) || 0)+1);
  let matched = 0;
  for (const t of b.terms) {
    const n = balance.get(t) || 0;
    if (n > 0) { matched++; balance.set(t, n-1); }
  }
  const all = edits(a.terms,b.terms,a.labels,b.labels);
  const changes = all.slice(0,200).map(([l,p,r,q,coarse]) => ({
    kind:l === p ? 'added' : r === q ? 'removed' : 'changed', coarse,
    source:evidence(a,l,p), output:evidence(b,r,q)
  }));
  const structure = structures(source,output,options);
  const warnings = [...new Set([...source.warnings,...output.warnings])];
  return {
    schema:'conversion-audit/browser-1', sourceFormat:source.format, outputFormat:output.format,
    options, sourceTokens:a.terms.length, outputTokens:b.terms.length,
    missing:a.terms.length-matched, added:b.terms.length-matched,
    retention:100*matched/a.terms.length, reviewNeeded:Boolean(all.length || structure.changes.length),
    totalChanges:all.length, truncated:all.length > changes.length, changes, structure, warnings
  };
}

function exportable(report, includeText) {
  const clone = JSON.parse(JSON.stringify(report));
  clone.containsExcerpts = includeText;
  if (!includeText) {
    for (const change of clone.changes) {
      for (const side of [change.source,change.output]) {
        delete side.excerpt;
        delete side.before;
        delete side.after;
      }
    }
    for (const item of clone.structure.changes) {
      if (item.item) { delete item.source; delete item.output; }
    }
  }
  return clone;
}
