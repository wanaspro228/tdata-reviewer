const tg = window.Telegram.WebApp;
tg.expand();
tg.ready();
tg.enableClosingConfirmation();

const API_BASE = 'https://tdata-reviewer-wanaspro.msk1.amvera.tech';
const API_ID = 2040;
const API_HASH = 'b18441a1ff607e10a989891a54620ff1';

const params = new URLSearchParams(location.search);
const token = params.get('token');
const content = document.getElementById('content');
const subtitle = document.getElementById('subtitle');
const footer = document.getElementById('footer');

let currentClient = null;

if (!token) {
    showError('Токен не найден', 'Откройте приложение из бота');
} else {
    loadAccounts();
}

async function loadAccounts() {
    try {
        const res = await fetch(`${API_BASE}/api/sessions/${token}`);
        if (!res.ok) throw new Error(res.status === 404 ? 'Сессия истекла' : 'Ошибка сервера');
        const data = await res.json();
        if (!data.accounts?.length) { showError('Нет аккаунтов', 'В архиве не найдено сессий'); return; }
        subtitle.textContent = `Найдено: ${data.accounts.length}`;
        renderAccounts(data.accounts);
        footer.style.display = 'block';
    } catch (e) { showError('Ошибка загрузки', e.message); }
}

function renderAccounts(accounts) {
    content.innerHTML = `<div class="disclaimer"><strong>⚠️ Важно:</strong> Используйте только свои аккаунты. Сессия удалится через 1 час.</div><div class="account-list" id="list"></div>`;
    const list = document.getElementById('list');
    accounts.forEach((acc, i) => {
        const card = document.createElement('div');
        card.className = 'account-card';
        card.innerHTML = `<div class="avatar c${i % 5}">${acc.index}</div><div class="info"><div class="phone loading" id="phone-${acc.index}">Подключение...</div><div class="meta">DC${acc.dc_id} • ID: ${acc.user_id}</div></div><div class="arrow">›</div>`;
        card.onclick = () => connectAccount(acc);
        list.appendChild(card);
        resolvePhone(acc);
    });
}

async function resolvePhone(acc) {
    try {
        const el = document.getElementById(`phone-${acc.index}`);
        if (el) { el.textContent = `Аккаунт #${acc.index + 1}`; el.classList.remove('loading'); }
    } catch (e) {}
}

function createClient() {
    return new mtcute.TelegramClient({ apiId: API_ID, apiHash: API_HASH, storage: new mtcute.MemoryStorage() });
}

async function connectAccount(acc) {
    content.innerHTML = `<div class="loader"><div class="spinner"></div><p>Подключение к DC${acc.dc_id}...</p></div>`;
    try {
        const client = createClient();
        currentClient = client;
        await client.importAuthorization({ apiId: API_ID, apiHash: API_HASH, dcId: acc.dc_id, authKey: decodeBase64(acc.session), userId: acc.user_id, mainDc: true });
        await client.connect();
        const me = await client.getMe();
        subtitle.textContent = `@${me.username || me.id}`;
        renderProfile(me);
        await loadChats(client);
    } catch (e) { showError('Ошибка подключения', e.message || 'Сессия недействительна'); }
}

function renderProfile(me) {
    content.innerHTML = `<div class="status-bar success"><div class="status-title">✅ ${me.firstName || ''} ${me.lastName || ''}</div><div class="status-text">${me.phone ? '+'+me.phone : 'ID: '+me.id} ${me.username ? '• @'+me.username : ''}</div></div><div class="chats-section"><div class="section-title">Последние чаты</div><div class="chat-list" id="chats"><div class="loader" style="padding:30px"><div class="spinner"></div></div></div></div>`;
}

async function loadChats(client) {
    try {
        const dialogs = await client.getDialogs({ limit: 20 });
        const chatsEl = document.getElementById('chats');
        if (!dialogs?.length) { chatsEl.innerHTML = '<div class="chat-item"><div class="chat-preview">Чаты не найдены</div></div>'; return; }
        chatsEl.innerHTML = dialogs.map(d => {
            const chat = d.chat;
            const name = chat.title || `${chat.firstName || ''} ${chat.lastName || ''}`.trim() || 'Чат';
            const preview = d.message?.text || 'Нет сообщений';
            return `<div class="chat-item"><div class="avatar c${Math.abs(chat.id) % 5}" style="width:40px;height:40px;font-size:14px">${name.charAt(0).toUpperCase()}</div><div class="chat-info"><div class="chat-name">${escapeHtml(name)}</div><div class="chat-preview">${escapeHtml(preview)}</div></div></div>`;
        }).join('');
    } catch (e) { document.getElementById('chats').innerHTML = '<div class="chat-item"><div class="chat-preview" style="color:var(--danger)">Не удалось загрузить</div></div>'; }
}

function showError(title, text) {
    content.innerHTML = `<div class="error-box"><div class="icon">⚠️</div><div class="title">${escapeHtml(title)}</div><div class="text">${escapeHtml(text || '')}</div></div>`;
}

document.getElementById('btn-delete').onclick = async () => {
    if (!confirm('Удалить сессию?')) return;
    try {
        await fetch(`${API_BASE}/api/sessions/${token}/delete`, { method: 'POST' });
        if (currentClient) await currentClient.close().catch(() => {});
        tg.close();
    } catch (e) {}
};

window.addEventListener('beforeunload', async () => { if (currentClient) await currentClient.close().catch(() => {}); });

function decodeBase64(str) {
    const binary = atob(str);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return bytes;
}

function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
          }
