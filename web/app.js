/* UI. All document content is rendered as text nodes. */
const $ = id => document.getElementById(id);
const paths = {
  book: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  code: 'M7 7l-5 5 5 5m10-10 5 5-5 5M14 3l-4 18',
  flask: 'M9 3h6m-5 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M7 15h10',
  file: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6v6h6M9 15h6m-3-3v6',
  close: 'M6 6l12 12M18 6 6 18',
  swap: 'M3 8h18l-4-4M21 16H3l4 4',
  sliders: 'M3 6h3m4 0h11M3 12h11m4 0h3M3 18h4m4 0h10M6 4v4m4-4v4m4 2v4m4-4v4M7 16v4m4-4v4',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  lock: 'M6 10h12q2 0 2 2v7q0 2-2 2H6q-2 0-2-2v-7q0-2 2-2M8 10V7a4 4 0 0 1 8 0v3m-4 5v2',
  print: 'M7 8V3h10v5M7 17H3V9h18v8h-4M7 14h10v7H7zM17 11h1',
  download: 'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5'
};
function drawIcon(container) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg'), path = document.createElementNS(ns, 'path');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  path.setAttribute('d', paths[container.dataset.icon]);
  svg.append(path);
  container.replaceChildren(svg);
}
document.querySelectorAll('[data-icon]').forEach(drawIcon);
function el(tag, cls, value) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (value !== undefined) n.textContent = value;
  return n;
}
const number = n => n.toLocaleString('en-US');
const emptyOptions = () => ({ignoreTitle:false, ignoreCase:false, ignorePunct:false});
const files = [null,null], areas = [$('left'), $('right')];
let options = emptyOptions(), report = null, demo = false, generation = 0, filter = 'all';

function showError(message) {
  $('error').hidden = !message;
  $('error').textContent = message;
}

function invalidate() {
  generation++;
  report = null;
  $('report').hidden = true;
  $('report').removeAttribute('aria-busy');
  $('findings').replaceChildren();
  $('scopeBody').replaceChildren();
  $('status').textContent = '';
  $('run').disabled = !files.every(Boolean);
  $('run').firstChild.nodeValue = 'Compare files';
  showError('');
}

function refreshFiles() {
  invalidate();
  areas.forEach((area,i) => {
    const file = files[i];
    area.classList.toggle('ready', Boolean(file));
    const icon = area.querySelector('.file-picture');
    if (file) icon.textContent = extension(file).toUpperCase();
    else drawIcon(icon);
    const label = i ? 'Choose exported file' : 'Choose original file';
    area.querySelector('.filename').textContent = file ? file.name : label;
    area.querySelector('.fileMeta').textContent = file ?
      (file.size < MiB ? number(Math.ceil(file.size / 1024)) + ' KB' : (file.size / MiB).toFixed(1) + ' MB') : '';
    area.querySelector('.hint').textContent = file ? 'Click to replace' : 'or drop it here';
    $('pick' + i).setAttribute('aria-label', file ? label + ' · Replace ' + file.name : label);
    $('remove' + i).hidden = !file;
    $('input' + i).value = '';
  });
  $('swap').disabled = !files.every(Boolean);
  $('clear').hidden = !files.some(Boolean);
  $('teaser').hidden = files.some(Boolean);
  $('demoFlag').hidden = !demo;
  const active = Object.values(options).filter(Boolean).length;
  $('optionCount').textContent = active || '';
}

function selectFiles(list, i) {
  const selected = Array.from(list);
  if (!selected.length) return;
  const bad = selected.find(f => !extensions.includes(extension(f)));
  if (bad || selected.length > 2) {
    invalidate();
    showError(selected.length > 2 ? 'Choose one pair of documents at a time.' :
      extension(bad) === 'pdf' ? 'For text-layer PDFs use the Python tool with the PDF extra.' :
      'Choose a DOCX, EPUB, Markdown, HTML or plain text file.');
    return;
  }
  if (selected.length === 2) [files[0], files[1]] = selected;
  else files[i] = selected[0];
  demo = false;
  refreshFiles();
}

areas.forEach((area,i) => {
  const input = $('input' + i), button = $('pick' + i);
  button.onclick = () => input.click();
  input.onchange = () => { selectFiles(input.files, i); input.value = ''; };
  $('remove' + i).onclick = () => {
    files[i] = null;
    demo = false;
    refreshFiles();
    button.focus();
  };
  button.ondragover = e => { e.preventDefault(); button.classList.add('drag'); };
  button.ondragleave = e => {
    if (!button.contains(e.relatedTarget)) button.classList.remove('drag');
  };
  button.ondrop = e => {
    e.preventDefault();
    button.classList.remove('drag');
    selectFiles(e.dataTransfer.files, i);
  };
});
// Avoid navigating away when a file lands outside the drop zones.
for (const type of ['dragover','drop']) document.addEventListener(type, e => e.preventDefault());
$('swap').onclick = () => { files.reverse(); refreshFiles(); };
$('clear').onclick = () => {
  files.fill(null);
  demo = false;
  options = emptyOptions();
  refreshFiles();
  $('pick0').focus();
};

function finding(kind, title, sides, coarse = false) {
  const [name, color] = {
    added:['Added','plus'], removed:['Removed','minus'], changed:['Changed','changed'],
    structure:['Structure','structure']
  }[kind];
  const item = el('article','finding'), header = el('div','finding-header'), pair = el('div','comparison');
  header.append(el('h3','',title + (coarse ? ' · broad match' : '')), el('span','tag ' + color,name));
  sides.forEach((value, i) => {
    const box = el('div','side'), label = i ? 'Export' : 'Original';
    const where = value?.location ? ' · ' + value.location : '';
    const p = el('p'), tone = i ? 'plus' : 'minus';
    if (kind === 'structure') {
      if (value === null) { p.textContent = 'No corresponding item'; p.className = 'absent'; }
      else p.append(el('mark',tone,String(value)));
    } else if (value.start === value.end) {
      p.textContent = 'No corresponding text';
      p.className = 'absent';
    } else {
      p.append(value.before, el('mark', tone, value.excerpt), value.after);
    }
    box.append(el('span','label',label + where),p);
    pair.append(box);
  });
  item.append(header,pair);
  return item;
}
const filters = Array.from(document.querySelectorAll('[data-filter]'));
const names = {all:'All',removed:'Removed',added:'Added',changed:'Changed',structure:'Structure'};
function showFindings(key) {
  filter = key;
  const items = $('findings');
  items.replaceChildren();
  const text = report.changes, structure = report.structure.changes;
  const totals = {all:text.length+structure.length,removed:0,added:0,changed:0,structure:structure.length};
  for (const c of text) totals[c.kind]++;
  for (const button of filters) {
    const k = button.dataset.filter;
    button.setAttribute('aria-pressed',String(k === key));
    button.textContent = names[k] + ' (' + totals[k] + ')';
    button.hidden = !totals[k];
  }
  document.querySelector('.tabs').hidden = !report.reviewNeeded;
  $('truncated').hidden = !report.truncated;
  for (const c of text) {
    if (key !== 'all' && key !== c.kind) continue;
    const title = {removed:'Missing passage', added:'New passage', changed:'Text changed'}[c.kind];
    items.append(finding(c.kind,title,[c.source,c.output],c.coarse));
  }
  if (key === 'all' || key === 'structure') {
    for (const c of structure) items.append(finding('structure',c.label,[c.source,c.output]));
  }
  if (!report.reviewNeeded) {
    items.append(el('p','empty','The extracted text matches in order, and all shared structure checks agree. Check layout, pictures and formulas separately.'));
  }
}
for (const b of filters) b.onclick = () => showFindings(b.dataset.filter);

function render(r) {
  report = r;
  const n = r.structure.counts.length;
  $('reportHeading').textContent = r.reviewNeeded ? 'Review changes' : 'No differences detected';
  $('retention').textContent = r.missing && r.retention >= 99.95 ? '>99.9%' :
    r.retention > 0 && r.retention < 0.05 ? '<0.1%' : Number(r.retention.toFixed(1)) + '%';
  $('fill').style.width = r.retention + '%';
  $('missing').textContent = number(r.missing);
  $('added').textContent = number(r.added);
  $('sourceCount').textContent = number(r.sourceTokens) + ' in original';
  $('exportCount').textContent = number(r.outputTokens) + ' in export';
  $('structures').textContent = n ? number(r.structure.changes.length) : '—';
  $('checks').textContent = n ? n + ' shared categories' : 'No shared categories';
  $('explain').textContent = 'Retention counts shared tokens regardless of order. Moves can appear as both a removal and an addition.';
  const scope = $('scopeBody');
  scope.replaceChildren();
  $('scope').open = false;
  const active = Object.keys(options).filter(k => options[k]).map(k => $(k).parentElement.textContent);
  if (active.length) {
    const notice = el('strong', '', 'Enabled options · ' + active.join(' · '));
    $('explain').append(el('br'), notice);
  }
  if (n) {
    const table = el('table'), head = table.createTHead().insertRow(), body = table.createTBody();
    for (const title of ['Feature','Original','Export']) head.append(el('th','',title));
    for (const c of r.structure.counts) {
      const row = body.insertRow();
      for (const value of [featureNames[c.key], c.source, c.output]) row.insertCell().textContent = value;
    }
    scope.append(table,el('p','','Heading levels and text, external link targets and supported note text are also checked in order. Each shows its first mismatch.'));
  }
  for (const warning of r.warnings) scope.append(el('p','',warning));
  scope.append(el('p','','Check layout and image or formula content manually. Long or repetitive edits may be grouped into a broad match. Highlights are excerpts.'));
  showFindings('all');
  $('report').hidden = false;
  $('status').textContent = $('reportHeading').textContent + '. ' + r.totalChanges + ' text regions and ' +
    r.structure.changes.length + ' structure findings.';
  $('reportHeading').focus({preventScroll:true});
  $('report').scrollIntoView({block:'start'});
}

async function run() {
  if (!files.every(Boolean)) return;
  invalidate();
  const id = generation;
  $('run').disabled = true;
  $('run').firstChild.nodeValue = 'Comparing…';
  $('status').textContent = 'Comparing documents locally.';
  $('report').setAttribute('aria-busy','true');
  try {
    const docs = await Promise.all(files.map(async (f,i) => {
      try { return await readDocument(f,options); }
      catch (e) { throw new Error((i ? 'Export. ' : 'Original. ') + e.message); }
    }));
    if (generation !== id) return;
    render(compareDocuments(docs[0],docs[1],options));
  } catch (e) {
    if (generation !== id) return;
    showError(e.message || 'Could not read these files.');
    $('status').textContent = '';
  } finally {
    if (generation === id) {
      $('run').disabled = false;
      $('run').firstChild.nodeValue = 'Compare files';
      $('report').removeAttribute('aria-busy');
    }
  }
}
$('run').onclick = run;
$('example').onclick = $('loadExample').onclick = () => {
  files[0] = new File([demoInput[0]],'coast.md');
  files[1] = new File([demoInput[1]],'coast.html');
  demo = true;
  options = emptyOptions();
  refreshFiles();
  run();
};
function openDialog(id) {
  $(id).returnValue = '';
  $(id).showModal();
}
$('guide').onclick = () => openDialog('guideDialog');
$('settings').onclick = () => {
  for (const k of Object.keys(options)) $(k).checked = options[k];
  openDialog('optionsDialog');
};
$('optionsDialog').onclose = () => {
  if ($('optionsDialog').returnValue !== 'save') return;
  const rerun = Boolean(report);
  options = Object.fromEntries(Object.keys(options).map(k => [k,$(k).checked]));
  refreshFiles();
  if (rerun) run();
};
$('download').onclick = () => {
  $('includeText').checked = false;
  openDialog('exportDialog');
};
$('exportDialog').onclose = () => {
  if ($('exportDialog').returnValue !== 'export' || !report) return;
  const data = exportable(report,$('includeText').checked);
  const blob = new Blob([JSON.stringify(data,null,2) + '\n'],{type:'application/json'});
  const link = el('a');
  link.href = URL.createObjectURL(blob);
  link.download = 'conversion-audit.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
};
let previousFilter;
window.addEventListener('beforeprint', () => {
  if (report) { previousFilter = filter; showFindings('all'); }
});
window.addEventListener('afterprint', () => {
  if (report && previousFilter) showFindings(previousFilter);
});
$('print').onclick = () => window.print();
refreshFiles();
