const tg = window.Telegram?.WebApp;
if (tg) tg.expand();

const state = {
  telegram_id: Number(tg?.initDataUnsafe?.user?.id || 6231980984),
  full_name: tg?.initDataUnsafe?.user?.first_name || 'Guest',
  role: 'buyer',
  user: null,
  ads: [],
  categories: [],
  currentShopType: null,
  selectedShop: null,
  selectedCategory: null,
  productSearch: '',
  cart: [],
  seller: null,
  king: null,
};

const q = (id) => document.getElementById(id);
const money = (n) => `${Number(n || 0).toLocaleString('ru-RU')} so'm`;

async function post(url, payload) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Server xatosi');
  return data;
}

function toast(text) {
  if (tg?.showAlert) tg.showAlert(text); else alert(text);
}

function switchView(viewId) {
  document.querySelectorAll('.view-block').forEach(x => x.classList.remove('active'));
  document.querySelectorAll('.nav-btn').forEach(x => x.classList.remove('active'));
  q(viewId)?.classList.add('active');
  document.querySelector(`.nav-btn[data-view="${viewId}"]`)?.classList.add('active');
}

document.querySelectorAll('.nav-btn').forEach(btn => {
  btn.addEventListener('click', () => switchView(btn.dataset.view));
});

function renderAds() {
  const box = q('adBanner');
  if (!state.ads.length) {
    box.classList.add('hidden');
    box.innerHTML = '';
    return;
  }
  box.classList.remove('hidden');
  box.innerHTML = state.ads.map(ad => `
    <div class="ad-card">
      <div>
        <div class="eyebrow">REKLAMA</div>
        <strong>${ad.title}</strong>
        <p>${ad.body || ''}</p>
      </div>
      ${ad.link_url ? `<a href="${ad.link_url}" target="_blank" class="gold-btn mini-link">Ochish</a>` : ''}
    </div>
  `).join('');
}

function renderBuyerCategories() {
  q('buyerCategories').innerHTML = state.categories.map(item => `
    <button class="category-card ${state.currentShopType === item.key ? 'selected' : ''}" onclick="selectCategory('${item.key}')">
      <span>${item.emoji}</span>
      <strong>${item.title}</strong>
    </button>
  `).join('');
}
window.selectCategory = async (shopType) => {
  state.currentShopType = shopType;
  state.selectedShop = null;
  state.selectedCategory = null;
  renderBuyerCategories();
  await loadBuyerShops();
};

async function bootstrap(lat = null, lon = null) {
  const data = await post('/api/bootstrap', { telegram_id: state.telegram_id, full_name: state.full_name, lat, lon });
  state.role = data.role;
  state.user = data.user;
  state.ads = data.ads || [];
  state.categories = data.categories || [];
  q('roleText').textContent = data.role === 'king' ? 'King admin paneli' : data.role === 'seller' ? 'Seller + xaridor paneli' : 'Xaridor paneli';
  q('locationBadge').textContent = (state.user?.lat && state.user?.lon) ? 'Lokatsiya bor' : 'Lokatsiya kerak';
  q('locationBadge').className = `status-pill ${(state.user?.lat && state.user?.lon) ? 'ok' : 'warn'}`;
  renderAds();
  renderBuyerCategories();
  await loadOrders();
  if (data.role === 'seller' || data.role === 'king') await loadSellerDashboard();
  if (data.role === 'king') await loadKingDashboard();
}

async function loadBuyerShops() {
  if (!state.currentShopType) return;
  const result = await post('/api/buyer/shops', { telegram_id: state.telegram_id, shop_type: state.currentShopType });
  const box = q('shopResults');
  if (result.requires_location) {
    box.innerHTML = `<div class="empty-box">Xarid uchun lokatsiya majburiy. Pastdagi tugma bilan yuboring.</div>`;
    q('radiusBadge').textContent = 'Radius: lokatsiya kerak';
    return;
  }
  q('radiusBadge').textContent = `Radius: ${result.used_radius_km} km`;
  if (!result.shops.length) {
    box.innerHTML = `<div class="empty-box">Yaqin atrofda ochiq do'kon topilmadi.</div>`;
    return;
  }
  box.innerHTML = result.shops.map(shop => `
    <button class="list-card ${state.selectedShop?.id === shop.id ? 'selected' : ''}" onclick="openShop(${shop.id})">
      <div>
        <strong>${shop.name}</strong>
        <span>${shop.address || ''}</span>
        <small>${shop.distance_km} km · ${shop.shop_type} · reyting ${shop.rating}</small>
      </div>
      <div class="status-pill ok">Ochiq</div>
    </button>
  `).join('');
}

window.openShop = async (shopId) => {
  state.selectedShop = { id: shopId };
  state.selectedCategory = null;
  await loadShopProducts();
};

async function loadShopProducts(query = '') {
  if (!state.selectedShop?.id) return;
  const data = await post('/api/buyer/shop-products', {
    telegram_id: state.telegram_id,
    shop_id: state.selectedShop.id,
    category: state.selectedCategory,
    query: query || state.productSearch || null,
  });
  state.selectedShop = data.shop;
  q('productCategories').innerHTML = ['Hammasi', ...(data.categories || [])].map(name => {
    const active = ((name === 'Hammasi' && !state.selectedCategory) || state.selectedCategory === name) ? 'active' : '';
    return `<button class="chip ${active}" onclick="filterProductCategory('${name.replace(/'/g, "\\'")}')">${name}</button>`;
  }).join('');
  const box = q('productGrid');
  if (!data.products.length) {
    box.innerHTML = `<div class="empty-box">Bu do'konda mahsulot topilmadi.</div>`;
    return;
  }
  box.innerHTML = data.products.map(p => `
    <div class="product-card">
      <div class="product-top">
        <div class="product-icon">${(p.name || '?').slice(0,1).toUpperCase()}</div>
        <div>
          <strong>${p.name}</strong>
          <span>${p.category || 'Bo\'limsiz'} · ${p.unit}</span>
        </div>
      </div>
      <div class="product-bottom">
        <strong>${money(p.price)}</strong>
        <button class="soft-btn" onclick="addProduct(${p.id})">Qo'shish</button>
      </div>
    </div>
  `).join('');
}

window.filterProductCategory = async (categoryName) => {
  state.selectedCategory = categoryName === 'Hammasi' ? null : categoryName;
  await loadShopProducts();
};

q('productSearch').addEventListener('input', async (e) => {
  state.productSearch = e.target.value.trim();
  await loadShopProducts(state.productSearch);
});

window.addProduct = async (productId) => {
  const data = await post('/api/cart/add', { telegram_id: state.telegram_id, product_id: productId, qty: 1 });
  state.cart = data.cart || [];
  renderCart();
  if (tg?.HapticFeedback) tg.HapticFeedback.impactOccurred('light');
};

window.removeProduct = async (productId) => {
  const data = await post('/api/cart/remove', { telegram_id: state.telegram_id, product_id: productId, qty: 1 });
  state.cart = data.cart || [];
  renderCart();
};

function renderCart() {
  q('cartTotal').textContent = money(state.cart.reduce((sum, x) => sum + Number(x.amount || 0), 0));
  const box = q('cartItems');
  if (!state.cart.length) {
    box.innerHTML = 'Savatcha bo\'sh.';
    box.classList.add('empty-box');
    return;
  }
  box.classList.remove('empty-box');
  box.innerHTML = state.cart.map(item => `
    <div class="list-card small-gap">
      <div>
        <strong>${item.name}</strong>
        <span>${item.qty} ${item.unit}</span>
      </div>
      <div class="row-actions">
        <strong>${money(item.amount)}</strong>
        <button class="soft-btn" onclick="removeProduct(${item.product_id})">O'chir</button>
      </div>
    </div>
  `).join('');
}

async function loadOrders() {
  const data = await post('/api/orders', { telegram_id: state.telegram_id });
  const box = q('buyerOrders');
  if (!data.orders.length) {
    box.innerHTML = 'Buyurtmalar hali yo\'q.';
    box.classList.add('empty-box');
    return;
  }
  box.classList.remove('empty-box');
  box.innerHTML = data.orders.map(o => `
    <div class="list-card small-gap">
      <div>
        <strong>#${o.id} · ${o.status}</strong>
        <span>${o.address_text || ''}</span>
      </div>
      <strong>${money(o.total_amount)}</strong>
    </div>
  `).join('');
}

q('checkoutBtn').addEventListener('click', async () => {
  try {
    const data = await post('/api/checkout', {
      telegram_id: state.telegram_id,
      customer_name: q('customerName').value.trim(),
      customer_phone: q('customerPhone').value.trim(),
      address_text: q('customerAddress').value.trim(),
      note: q('customerNote').value.trim(),
    });
    toast(`Buyurtma yuborildi. #${data.order_id}`);
    state.cart = [];
    renderCart();
    await loadOrders();
  } catch (e) {
    toast(e.message);
  }
});

async function loadSellerDashboard() {
  try {
    const data = await post('/api/seller/dashboard', { telegram_id: state.telegram_id });
    state.seller = data;
    q('sTodayOnline').textContent = money(data.stats.today_orders_amount);
    q('sTodayOffline').textContent = money(data.stats.today_offline_amount);
    q('sTodayTotal').textContent = money(data.stats.today_total_amount);
    q('sMonthTotal').textContent = money(data.stats.month_total_amount);
    q('sellerShopMeta').classList.remove('empty-box');
    q('sellerShopMeta').innerHTML = `
      <div class="shop-headline">
        <strong>${data.shop.name}</strong>
        <span>${data.shop.address || ''}</span>
        <small>${data.shop.shop_type || 'general'} · ${data.shop.is_open ? 'ochiq' : 'yopiq'} · reyting ${data.shop.rating}</small>
      </div>
    `;
    q('shopNameInput').value = data.shop.name || '';
    q('shopAddressInput').value = data.shop.address || '';
    q('shopTypeInput').value = data.shop.shop_type || '';
    q('shopImageInput').value = data.shop.image_url || '';

    q('sellerOrders').innerHTML = data.orders.length ? data.orders.map(o => `
      <div class="list-card">
        <div>
          <strong>#${o.id} · ${o.customer_name || 'Mijoz'}</strong>
          <span>${o.status} · ${o.address_text || ''}</span>
        </div>
        <div class="row-actions wrap">
          <strong>${money(o.total_amount)}</strong>
          <button class="soft-btn" onclick="changeStatus(${o.id}, 'accepted')">Qabul</button>
          <button class="soft-btn" onclick="changeStatus(${o.id}, 'delivered')">Yetkazildi</button>
        </div>
      </div>
    `).join('') : 'Buyurtma yo\'q.';

    q('sellerProducts').innerHTML = data.products.length ? data.products.map(p => `
      <div class="list-card small-gap">
        <div>
          <strong>${p.name}</strong>
          <span>${p.category || ''} · ${p.unit}</span>
        </div>
        <strong>${money(p.price)}</strong>
      </div>
    `).join('') : 'Mahsulotlar yo\'q.';

    q('sellerNotices').innerHTML = data.notices.length ? data.notices.map(n => `
      <div class="list-card small-gap">
        <div>
          <strong>${n.title}</strong>
          <span>${n.notice_type} · ${n.created_at}</span>
          <small>${n.body}</small>
        </div>
      </div>
    `).join('') : 'Hozircha ichki xabar yo\'q.';
  } catch (e) {
    q('sellerShopMeta').innerHTML = e.message;
  }
}

window.changeStatus = async (orderId, status) => {
  try {
    await post('/api/seller/order-status', { telegram_id: state.telegram_id, order_id: orderId, status });
    await loadSellerDashboard();
  } catch (e) { toast(e.message); }
};

q('saveOfflineBtn').addEventListener('click', async () => {
  try {
    await post('/api/seller/offline-sale', {
      telegram_id: state.telegram_id,
      amount: Number(q('offlineAmount').value || 0),
      note: q('offlineNote').value.trim(),
    });
    q('offlineAmount').value = '';
    q('offlineNote').value = '';
    await loadSellerDashboard();
    toast('Offline savdo qo\'shildi');
  } catch (e) { toast(e.message); }
});

q('toggleShopBtn').addEventListener('click', async () => {
  try {
    await post('/api/seller/toggle-open', { telegram_id: state.telegram_id });
    await loadSellerDashboard();
  } catch (e) { toast(e.message); }
});

q('saveShopProfileBtn').addEventListener('click', async () => {
  try {
    await post('/api/seller/profile', {
      telegram_id: state.telegram_id,
      name: q('shopNameInput').value.trim(),
      address: q('shopAddressInput').value.trim(),
      shop_type: q('shopTypeInput').value.trim(),
      image_url: q('shopImageInput').value.trim(),
    });
    await loadSellerDashboard();
    toast('Do\'kon profili saqlandi');
  } catch (e) { toast(e.message); }
});

async function loadKingDashboard() {
  try {
    const data = await post('/api/king/dashboard', { telegram_id: state.telegram_id });
    state.king = data;
    q('kUsers').textContent = data.overview.users_total;
    q('kSellers').textContent = data.overview.sellers_total;
    q('kTodayOrders').textContent = data.overview.today_orders;
    q('kTotalAmount').textContent = money(data.overview.platform_total_amount);

    q('adsList').innerHTML = data.ads.length ? data.ads.map(ad => `
      <div class="list-card small-gap">
        <div>
          <strong>${ad.title}</strong>
          <span>${ad.placement} · ${ad.is_active ? 'aktiv' : 'o\'chiq emas'}</span>
          <small>${ad.body || ''}</small>
        </div>
        <button class="soft-btn" onclick="toggleAd(${ad.id}, ${ad.is_active ? 0 : 1})">${ad.is_active ? 'O\'chirish' : 'Yoqish'}</button>
      </div>
    `).join('') : 'Reklamalar yo\'q.';

    q('noticeList').innerHTML = data.latest_notices.length ? data.latest_notices.map(n => `
      <div class="list-card small-gap">
        <div>
          <strong>${n.title}</strong>
          <span>${n.notice_type} · ${n.target_seller_id || 'barcha sellerlar'}</span>
          <small>${n.body}</small>
        </div>
      </div>
    `).join('') : 'Ichki xabarlar yo\'q.';

    q('sellerAdminList').innerHTML = data.sellers.length ? data.sellers.map(s => `
      <div class="list-card">
        <div>
          <strong>${s.shop_name || s.full_name || s.telegram_id}</strong>
          <span>ID ${s.telegram_id} · ${s.shop_type || 'general'} · ${s.is_open ? 'ochiq' : 'yopiq'}</span>
          <small>Online ${money(s.orders_amount)} · Offline ${money(s.offline_amount)}</small>
        </div>
        <div class="row-actions wrap">
          <span class="status-pill ${s.is_active ? 'ok' : 'warn'}">${s.is_active ? 'aktiv' : 'bloklangan'}</span>
          <button class="soft-btn" onclick="${s.is_active ? 'blockSeller' : 'unblockSeller'}(${s.telegram_id})">${s.is_active ? 'Bloklash' : 'Ochish'}</button>
        </div>
      </div>
    `).join('') : 'Sellerlar topilmadi.';
  } catch (e) {
    q('sellerAdminList').innerHTML = e.message;
  }
}

window.toggleAd = async (adId, isActive) => {
  try {
    await post('/api/king/ads/toggle', { telegram_id: state.telegram_id, ad_id: adId, is_active: isActive });
    await loadKingDashboard();
    await bootstrap(state.user?.lat, state.user?.lon);
  } catch (e) { toast(e.message); }
};
window.blockSeller = async (targetUserId) => {
  try { await post('/api/king/users/block', { telegram_id: state.telegram_id, target_user_id: targetUserId }); await loadKingDashboard(); } catch (e) { toast(e.message); }
};
window.unblockSeller = async (targetUserId) => {
  try { await post('/api/king/users/unblock', { telegram_id: state.telegram_id, target_user_id: targetUserId }); await loadKingDashboard(); } catch (e) { toast(e.message); }
};

q('createAdBtn').addEventListener('click', async () => {
  try {
    await post('/api/king/ads/create', {
      telegram_id: state.telegram_id,
      title: q('adTitle').value.trim(),
      body: q('adBody').value.trim(),
      image_url: q('adImage').value.trim(),
      link_url: q('adLink').value.trim(),
      placement: 'buyer_top',
      is_active: 1,
    });
    q('adTitle').value = '';
    q('adBody').value = '';
    q('adImage').value = '';
    q('adLink').value = '';
    await loadKingDashboard();
    await bootstrap(state.user?.lat, state.user?.lon);
    toast('Reklama qo\'shildi');
  } catch (e) { toast(e.message); }
});

q('sendNoticeBtn').addEventListener('click', async () => {
  try {
    await post('/api/king/notices/create', {
      telegram_id: state.telegram_id,
      title: q('noticeTitle').value.trim(),
      body: q('noticeBody').value.trim(),
      target_seller_id: q('noticeTarget').value.trim() ? Number(q('noticeTarget').value.trim()) : null,
      notice_type: q('noticeType').value.trim() || 'info',
    });
    q('noticeTitle').value = '';
    q('noticeBody').value = '';
    q('noticeTarget').value = '';
    q('noticeType').value = '';
    await loadKingDashboard();
    await loadSellerDashboard();
    toast('Seller xabari yuborildi');
  } catch (e) { toast(e.message); }
});

q('refreshAll').addEventListener('click', async () => {
  await bootstrap(state.user?.lat, state.user?.lon);
  renderCart();
});

q('sendLocationBtn').addEventListener('click', () => requestLocation());

function requestLocation() {
  if (!navigator.geolocation) {
    toast('Brauzer lokatsiyani qo\'llamaydi');
    return;
  }
  navigator.geolocation.getCurrentPosition(async (pos) => {
    await bootstrap(pos.coords.latitude, pos.coords.longitude);
    toast('Lokatsiya saqlandi');
  }, () => toast('Lokatsiya olinmadi'));
}

async function startApp() {
  renderCart();
  if (navigator.geolocation) {
    navigator.geolocation.getCurrentPosition(
      (pos) => bootstrap(pos.coords.latitude, pos.coords.longitude),
      () => bootstrap(),
      { enableHighAccuracy: true, timeout: 5000 }
    );
  } else {
    bootstrap();
  }
}

startApp();
