export const capacityColumns = ['work_center', 'item', 'unit', 'rate', 'equipment', 'per_machine',
  'dedicated', 'clock_pct', 'live_capacity', 'extra', 'inputs', 'coproducts'];
const phaseColumns = ['Work center', 'Recipe or extraction', 'Unit per minute', 'Campaign rate',
  'Equipment', 'Per machine at 100%', 'Dedicated machines at or below 100%', 'Clock % each if dedicated',
  'Live capacity/min', 'Minimum extra machines if live capacity reserved', 'Inputs/min at campaign rate', 'Co-products/min'];
const extraColumns = ['Configured live machines', 'Live output/min (snapshot)', 'Recipe unlocked'];
export const csvBytes = 256 * 1024;

function csvRows(text) {
  const rows = [];
  let row = [], field = '', quoted = false, closed = false;
  function endField() {
    row.push(field);
    if (row.length > 15) throw new Error('Capacity CSV has too many columns.');
    field = '';
    closed = false;
  }
  function endRow() {
    endField();
    if (row.length > 1 || row[0]) rows.push(row);
    if (rows.length > 1001) throw new Error('Use at most 1,000 capacity rows.');
    row = [];
  }
  for (let n = 0; n < text.length; n++) {
    const c = text[n];
    if (quoted) {
      if (c !== '"') field += c;
      else if (text[n + 1] === '"') { field += '"'; n++; }
      else { quoted = false; closed = true; }
    } else if (c === ',') endField();
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[n + 1] === '\n') n++;
      endRow();
    } else if (c === '"' && !field && !closed) quoted = true;
    else if (closed || c === '"') throw new Error('Check the quotation marks in the capacity CSV.');
    else field += c;
  }
  if (quoted) throw new Error('Close the quoted field at the end of the capacity CSV.');
  endRow();
  return rows;
}

export function capacityCsv(rows = []) {
  return [capacityColumns, ...rows].map(row => row.map(value => {
    const s = String(value ?? '');
    return /[",\r\n]/.test(s) ? '"' + s.replaceAll('"', '""') + '"' : s;
  }).join(',')).join('\n');
}

export function parseCapacity(text) {
  if (Buffer.byteLength(text) > csvBytes) throw new Error('Capacity CSV must fit within 256 KiB.');
  const [header, ...rows] = csvRows(text.replace(/^\uFEFF/, ''));
  if (!header) throw new Error('Include the capacity header. Use a header alone to clear the sheet.');
  const names = header.map(s => s.trim());
  const phase = names.includes(phaseColumns[0]);
  const required = phase ? phaseColumns : capacityColumns;
  const allowed = phase ? [...required, ...extraColumns] : required;
  if (new Set(names).size !== names.length || names.some(n => !allowed.includes(n)) || required.some(n => !names.includes(n))) {
    throw new Error('Use the displayed ledger headers or the Phase 4 capacity CSV headers.');
  }
  const seen = new Set();
  return rows.map((row, index) => {
    const label = 'Capacity row ' + (index + 2);
    if (row.length !== names.length) throw new Error(label + ' must have the same number of columns as the header.');
    const values = Object.fromEntries(capacityColumns.map((key, i) => [key, row[names.indexOf(required[i])].trim()]));
    for (const [key, value] of Object.entries(values)) {
      if (value.length > 2000 || /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(value)) throw new Error(label + ' contains invalid or oversized text.');
      if (!value && !['inputs', 'coproducts'].includes(key)) throw new Error(label + ' needs a value for ' + key + '.');
    }
    if (seen.has(values.item)) throw new Error(label + ' repeats an item. Use one row per item.');
    seen.add(values.item);
    for (const key of ['rate', 'per_machine', 'dedicated', 'clock_pct', 'live_capacity', 'extra']) {
      const value = values[key];
      if (!/^\d{1,20}(\.\d{1,12})?$/.test(value)) throw new Error(label + ' needs a nonnegative decimal for ' + key + '.');
      if (['dedicated', 'extra'].includes(key) && (!/^\d+$/.test(value) || Number(value) > 2147483647)) {
        throw new Error(label + ' needs a nonnegative 32-bit integer for ' + key + '.');
      }
    }
    return values;
  });
}
