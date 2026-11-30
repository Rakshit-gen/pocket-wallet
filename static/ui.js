'use strict';

const get = (id) => document.getElementById(id);
const dialog = document.querySelector('dialog');
const form = dialog.querySelector('form');
const fields = form.elements;
const money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' });
const date = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
const labels = { create: 'New account', deposit: 'Deposit', transfer: 'Transfer' };
const endpoints = { create: 'accounts', deposit: 'deposits', transfer: 'transfers' };
let overview = { accounts: [], activity: [] };
let action;
let pending = false;
let attempt;

function element(tag, value, className) {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}

async function request(path, options) {
  const response = await fetch('/api/' + path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'The wallet could not complete the request.');
  return data;
}

async function refresh() {
  overview = await request('overview');
  const { accounts } = overview;
  const total = accounts.reduce((sum, account) => sum + BigInt(account.balance_paise), 0n);
  const [rupees, paise] = [total / 100n, total % 100n];
  get('total').textContent = '₹' + rupees.toLocaleString('en-IN') + '.' + String(paise).padStart(2, '0');
  get('count').textContent = accounts.length + (accounts.length === 1 ? ' account' : ' accounts');
  document.querySelector('[data-action=deposit]').disabled = accounts.length < 1;
  document.querySelector('[data-action=transfer]').disabled = accounts.length < 2;
  get('accounts').replaceChildren(...accounts.map(({ name, balance_paise }) => {
    const card = element('article', '', 'card');
    const title = element('p', '', 'account-name');
    const initial = element('span', Array.from(name)[0].toLocaleUpperCase(), 'mark');
    initial.setAttribute('aria-hidden', 'true');
    title.append(initial, element('span', name));
    card.append(title, element('p', money.format(balance_paise / 100), 'balance'));
    return card;
  }));
  if (!accounts.length) {
    get('accounts').append(element('p', 'Create an account to start using your wallet.', 'card empty'));
  }
  renderActivity();
}

function renderActivity() {
  const filter = get('filter').value;
  const entries = overview.activity.filter((entry) =>
    filter === 'all' || (filter === 'transfer' ? entry.source : !entry.source));
  get('activity').replaceChildren(...entries.map((entry) => {
    const row = element('li', '', 'row');
    const mark = element('span', entry.source ? '↗' : '＋', 'mark');
    mark.setAttribute('aria-hidden', 'true');
    const detail = element('div', '');
    const label = entry.source ? entry.source_name + ' → ' + entry.destination_name : 'Deposit to ' + entry.destination_name;
    detail.append(element('strong', label), element('small', date.format(new Date(entry.created_at))));
    const amount = money.format(entry.amount_paise / 100);
    row.append(mark, detail, element('span', entry.source ? amount : '+' + amount,
      entry.source ? 'amount' : 'amount deposit'));
    return row;
  }));
  if (!entries.length) get('activity').append(element('li', 'No matching payments yet.', 'empty'));
}

function updateDestination() {
  for (const option of fields.destination.options) {
    option.disabled = action === 'transfer' && option.value === fields.source.value;
  }
  if (fields.destination.selectedOptions[0]?.disabled) {
    fields.destination.value = [...fields.destination.options].find((option) => !option.disabled).value;
  }
}

function openForm(nextAction) {
  action = nextAction;
  form.reset();
  get('form-error').textContent = '';
  get('form-title').textContent = labels[action];
  get('submit').textContent = action === 'create' ? 'Create account' : labels[action];
  get('destination-label').textContent = action === 'deposit' ? 'Account' : 'To';
  for (const [field, enabled] of Object.entries({
    name: action === 'create',
    source: action === 'transfer',
    destination: action !== 'create',
    amount: action !== 'create',
  })) {
    get(field + '-field').hidden = !enabled;
    fields[field].disabled = !enabled;
    fields[field].required = enabled;
  }
  for (const select of [fields.source, fields.destination]) {
    select.replaceChildren(...overview.accounts.map(({ name, id }) => new Option(name, id)));
  }
  updateDestination();
  dialog.showModal();
  (action === 'create' ? fields.name : action === 'transfer' ? fields.source : fields.destination).focus();
}

function paymentAmount(value) {
  const match = /^(\d{1,10})(?:\.(\d{1,2}))?$/.exec(value.trim());
  if (!match) throw new Error('Enter rupees with up to two decimal places, for example 125.50.');
  const amount = Number(match[1]) * 100 + Number((match[2] || '').padEnd(2, '0'));
  if (amount < 1 || amount > 999999999999) throw new Error('Enter an amount from ₹0.01 to ₹9,99,99,99,999.99.');
  return amount;
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (pending) return;
  get('form-error').textContent = '';
  pending = true;
  get('submit').disabled = true;
  get('close').disabled = true;
  try {
    const payload = action === 'create' ? { name: fields.name.value.trim() } : {
      destination: fields.destination.value,
      amount_paise: paymentAmount(fields.amount.value),
    };
    if (action === 'transfer') payload.source = fields.source.value;
    const body = JSON.stringify(payload);
    const signature = action + body;
    if (attempt?.signature !== signature) attempt = { signature, key: crypto.randomUUID() };
    await request(endpoints[action], {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Idempotency-Key': attempt.key },
      body,
    });
    attempt = undefined;
    dialog.close();
    get('status').textContent = {
      create: 'Account created.', deposit: 'Deposit complete.', transfer: 'Transfer complete.',
    }[action];
    try {
      await refresh();
    } catch {
      get('status').textContent += ' Reload to see the updated balances.';
    }
  } catch (error) {
    get('form-error').textContent = error.message;
  } finally {
    pending = false;
    get('submit').disabled = false;
    get('close').disabled = false;
  }
});

fields.source.addEventListener('change', updateDestination);
get('close').addEventListener('click', () => dialog.close());
get('filter').addEventListener('change', renderActivity);
dialog.addEventListener('cancel', (event) => { if (pending) event.preventDefault(); });
document.querySelectorAll('[data-action]').forEach((button) => {
  button.addEventListener('click', () => { if (!pending) openForm(button.dataset.action); });
});
refresh().catch(() => {
  get('status').textContent = 'Could not load your wallet. Reload to try again.';
});
