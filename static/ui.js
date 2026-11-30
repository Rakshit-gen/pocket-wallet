'use strict';

const get = (id) => document.getElementById(id);
const dialog = get('payment');
if (location.hostname.endsWith('.onrender.com') || location.hostname.endsWith('.trycloudflare.com')) {
  document.querySelector('.local').textContent = 'Shared demo';
}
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
  get('accounts').replaceChildren(...accounts.map(({ id, name, balance_paise }) => {
    const card = element('article', '', 'card');
    const title = element('p', '', 'account-name');
    title.append(element('span', name));
    const statement = element('button', 'Statement', 'quiet');
    statement.type = 'button';
    statement.setAttribute('aria-label', 'Statement for ' + name);
    statement.addEventListener('click', () => openStatement(id));
    card.append(title, element('p', money.format(balance_paise / 100), 'balance'), statement);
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
    return activityRow(entry, () => openReceipt(entry.id));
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

const detail = get('detail');
let detailRequest = 0;

function activityRow(entry, inspect) {
  const row = element('li', '', 'row');
  const label = entry.source ? entry.source_name + ' → ' + entry.destination_name : 'Deposit to ' + entry.destination_name;
  const button = element('button', '', 'activity-button');
  button.type = 'button';
  const description = element('span', '');
  description.append(element('strong', label), element('small', date.format(new Date(entry.created_at))));
  button.addEventListener('click', inspect);
  const change = entry.change_paise ?? entry.amount_paise;
  const sign = change < 0 ? '−' : (!entry.source || entry.change_paise !== undefined ? '+' : '');
  button.append(description, element('span', sign + money.format(Math.abs(change) / 100),
    sign === '+' ? 'amount deposit' : 'amount'));
  row.append(button);
  return row;
}

function showDetail(title) {
  get('detail-title').textContent = title;
  get('detail-summary').textContent = 'Loading…';
  get('receipt-data').replaceChildren();
  get('statement-data').replaceChildren();
  get('export').hidden = true;
  get('more').hidden = true;
  get('more').disabled = false;
  if (!detail.open) detail.showModal();
  return ++detailRequest;
}

async function openReceipt(id, returnToStatement) {
  const token = showDetail('Receipt #' + id);
  try {
    const entry = await request('receipts/' + id);
    if (token !== detailRequest) return;
    get('detail-summary').textContent = money.format(entry.amount_paise / 100);
    for (const [label, value] of [
      ['Type', entry.source ? 'Transfer' : 'Deposit'],
      ['From', entry.source_name || 'Deposit'],
      ['To', entry.destination_name],
      ['Date', date.format(new Date(entry.created_at))],
    ]) {
      get('receipt-data').append(element('dt', label), element('dd', value));
    }
    if (returnToStatement) {
      get('more').textContent = 'Back to statement';
      get('more').onclick = returnToStatement;
      get('more').hidden = false;
    }
  } catch (error) {
    if (token === detailRequest) get('detail-summary').textContent = error.message;
  }
}

async function openStatement(id) {
  const token = showDetail('Account statement');
  const path = 'accounts/' + id + '/statement';
  async function load(before) {
    const more = get('more');
    more.disabled = true;
    try {
      const { account, activity, next_before } = await request(path + (before ? '?before=' + before : ''));
      if (token !== detailRequest) return;
      get('detail-title').textContent = account.name + ' statement';
      get('detail-summary').textContent = 'Current balance ' + money.format(account.balance_paise / 100);
      get('statement-data').append(...activity.map((entry) =>
        activityRow(entry, () => openReceipt(entry.id, () => openStatement(id)))));
      if (!activity.length && !before) get('statement-data').append(element('li', 'No payments yet.', 'empty'));
      get('export').href = '/api/' + path + '.csv';
      get('export').hidden = false;
      more.hidden = next_before === null;
      more.textContent = 'Load older';
      more.onclick = () => load(next_before);
    } catch (error) {
      if (token === detailRequest) get('detail-summary').textContent = error.message;
    } finally {
      if (token === detailRequest) more.disabled = false;
    }
  }
  await load();
}

get('detail-close').addEventListener('click', () => detail.close());
detail.addEventListener('close', () => { detailRequest += 1; });

refresh().catch(() => {
  get('status').textContent = 'Could not load your wallet. Reload to try again.';
});
