/* Queens Cove — Frontend JavaScript */

const API_BASE = '/api';

// ──────────────────────────────────────
// PUBLIC SITE
// ──────────────────────────────────────

async function loadGallery() {
    const container = document.getElementById('gallery-container');
    if (!container) return;

    try {
        const res = await fetch(`${API_BASE}/gallery`);
        const images = await res.json();

        if (images.length === 0) {
            container.parentElement.style.display = 'none';
            return;
        }

        container.innerHTML = images.map((src, i) =>
            `<img src="${src}" alt="Queens Cove property photo" class="${i === 0 ? 'gallery-hero' : ''}" loading="lazy">`
        ).join('');
    } catch (e) {
        container.parentElement.style.display = 'none';
    }
}

async function loadRooms() {
    const container = document.getElementById('rooms-container');
    if (!container) return;

    try {
        const res = await fetch(`${API_BASE}/rooms`);
        const rooms = await res.json();

        if (rooms.length === 0) {
            container.innerHTML = '<p>No rooms available at this time. Please check back soon!</p>';
            return;
        }

        const icons = {
            'front_house': '🏠',
            'back_house': '🏡',
        };

        container.innerHTML = rooms.map(room => `
            <div class="room-card" data-room-id="${room.id}">
                <div class="card-img">${icons[room.house] || '🏠'}</div>
                <div class="card-body">
                    <h3>${room.name}</h3>
                    <div class="location">
                        ${room.house.replace('_', ' ')} · ${room.floor || 'ground'} floor · ${room.beds}
                    </div>
                    <p style="font-size:0.9rem;color:#6b7280;margin-bottom:0.75rem">
                        ${room.description ? room.description.substring(0, 120) + '...' : ''}
                    </p>
                    <div class="features">
                        ${room.has_ocean_view ? '<span class="feature highlight">Ocean View</span>' : ''}
                        ${room.has_private_bath ? '<span class="feature highlight">Private Bath</span>' : ''}
                        ${(room.amenities || []).filter(a => ['wifi','ac','parking','kitchen_access'].includes(a))
                            .map(a => `<span class="feature">${a.replace('_',' ')}</span>`).join('')}
                    </div>
                    <div class="price">
                        <div>
                            <div class="base">$${room.weekly_base_rent}/wk</div>
                        </div>
                        <button class="btn btn-primary" onclick="selectRoom(${room.id}, '${room.name}')">
                            Inquire
                        </button>
                    </div>
                </div>
            </div>
        `).join('');

        // Also populate the room dropdown
        const roomSelect = document.getElementById('room_id');
        if (roomSelect) {
            roomSelect.innerHTML = '<option value="">Any available room</option>' +
                rooms.map(r => `<option value="${r.id}">${r.name} — $${r.weekly_base_rent}/wk base</option>`).join('');
        }
    } catch (e) {
        container.innerHTML = '<p>Unable to load rooms. Please try again later.</p>';
        console.error('Error loading rooms:', e);
    }
}

function selectRoom(roomId, roomName) {
    const roomSelect = document.getElementById('room_id');
    if (roomSelect) roomSelect.value = roomId;

    document.getElementById('inquiry-section')?.scrollIntoView({ behavior: 'smooth' });
}

async function submitInquiry(event) {
    event.preventDefault();
    const form = event.target;
    const btn = form.querySelector('button[type="submit"]');
    const resultDiv = document.getElementById('inquiry-result');

    btn.disabled = true;
    btn.textContent = 'Submitting...';

    const data = {
        first_name: form.first_name.value,
        last_name: form.last_name.value,
        email: form.email.value,
        phone: form.phone.value || null,
        room_id: form.room_id.value ? parseInt(form.room_id.value) : null,
        check_in: form.check_in.value,
        check_out: form.check_out.value,
        num_guests: parseInt(form.num_guests.value) || 1,
        employment: form.employment.value || null,
        reason_for_stay: form.reason_for_stay.value || null,
        message: form.message.value || null,
        selected_addons: getSelectedAddons(),
    };

    try {
        const res = await fetch(`${API_BASE}/inquiries`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data),
        });

        const result = await res.json();

        if (res.ok) {
            resultDiv.innerHTML = `
                <div style="background:#d1fae5;border:2px solid #059669;border-radius:10px;padding:1.5rem;margin-top:1rem">
                    <h3 style="color:#059669">Mahalo! Your inquiry has been received.</h3>
                    <p>We've matched you with <strong>${result.room || 'a room'}</strong>.</p>
                    <p>You'll receive a detailed response at <strong>${data.email}</strong> shortly.</p>
                    <p>Booking reference: #${result.booking_id || 'pending'}</p>
                </div>
            `;
            form.reset();
        } else {
            throw new Error(result.detail || 'Submission failed');
        }
    } catch (e) {
        resultDiv.innerHTML = `
            <div style="background:#fee2e2;border:2px solid #dc2626;border-radius:10px;padding:1.5rem;margin-top:1rem">
                <h3 style="color:#dc2626">Oops! Something went wrong.</h3>
                <p>${e.message}. Please try again or contact us directly.</p>
            </div>
        `;
    } finally {
        btn.disabled = false;
        btn.textContent = 'Submit Inquiry';
    }
}

function getSelectedAddons() {
    const addons = [];
    document.querySelectorAll('.addon-checkbox:checked').forEach(cb => {
        addons.push({ addon_key: cb.value, quantity: 1 });
    });
    return addons;
}


// ──────────────────────────────────────
// ADMIN DASHBOARD
// ──────────────────────────────────────

async function loadDashboard() {
    const container = document.getElementById('dashboard-content');
    if (!container) return;

    try {
        const res = await fetch(`${API_BASE}/admin/dashboard`);
        const data = await res.json();

        document.getElementById('stat-occupied').textContent = data.occupied_rooms;
        document.getElementById('stat-available').textContent = data.available_rooms;
        document.getElementById('stat-inquiries').textContent = data.pending_inquiries;
        document.getElementById('stat-revenue').textContent = `$${data.monthly_revenue.toLocaleString()}`;
        document.getElementById('stat-occupancy').textContent = `${data.occupancy_rate}%`;
        document.getElementById('stat-overdue').textContent = data.overdue_payments;

        // Load bookings
        await loadBookings();
        await loadTenants();

    } catch (e) {
        console.error('Dashboard load error:', e);
    }
}

async function loadBookings() {
    try {
        const res = await fetch(`${API_BASE}/admin/bookings`);
        const bookings = await res.json();

        const tbody = document.getElementById('bookings-tbody');
        if (!tbody) return;

        tbody.innerHTML = bookings.map(b => `
            <tr>
                <td>#${b.id}</td>
                <td>${b.tenant}</td>
                <td>${b.room}</td>
                <td>${b.check_in}</td>
                <td>${b.check_out}</td>
                <td>$${b.weekly_total}/wk</td>
                <td>
                    <span class="badge badge-${b.status}">${b.status}</span>
                </td>
                <td>
                    <select onchange="updateBooking(${b.id}, this.value)" style="font-size:0.8rem;padding:0.25rem">
                        <option value="">Action...</option>
                        <option value="application">Application</option>
                        <option value="approved">Approve</option>
                        <option value="confirmed">Confirm</option>
                        <option value="active">Activate</option>
                        <option value="completed">Complete</option>
                        <option value="cancelled">Cancel</option>
                        <option value="rejected">Reject</option>
                    </select>
                </td>
            </tr>
        `).join('');
    } catch (e) {
        console.error('Bookings load error:', e);
    }
}

async function loadTenants() {
    try {
        const res = await fetch(`${API_BASE}/admin/tenants`);
        const tenants = await res.json();

        const tbody = document.getElementById('tenants-tbody');
        if (!tbody) return;

        tbody.innerHTML = tenants.map(t => `
            <tr>
                <td>${t.name}</td>
                <td>${t.email}</td>
                <td>${t.phone || '-'}</td>
                <td>${t.employment || '-'}</td>
                <td>${t.source}</td>
                <td>
                    <button class="btn btn-secondary" style="font-size:0.8rem;padding:0.25rem 0.5rem"
                        onclick="screenTenant(${t.id})">Screen</button>
                </td>
            </tr>
        `).join('');
    } catch (e) {
        console.error('Tenants load error:', e);
    }
}

async function updateBooking(bookingId, status) {
    if (!status) return;
    try {
        await fetch(`${API_BASE}/admin/bookings/${bookingId}?status=${status}`, {
            method: 'PUT',
        });
        await loadBookings();
        await loadDashboard();
    } catch (e) {
        alert('Error updating booking: ' + e.message);
    }
}

async function screenTenant(tenantId) {
    const resultDiv = document.getElementById('screening-result');
    if (resultDiv) resultDiv.innerHTML = '<p>Screening tenant...</p>';

    try {
        const res = await fetch(`${API_BASE}/admin/tenants/${tenantId}/screen`, {
            method: 'POST',
        });
        const data = await res.json();
        if (resultDiv) {
            resultDiv.innerHTML = `
                <div class="panel">
                    <h3>Screening Result — Tenant #${tenantId}</h3>
                    <div style="white-space:pre-wrap">${data.assessment}</div>
                </div>
            `;
        }
    } catch (e) {
        if (resultDiv) resultDiv.innerHTML = `<p style="color:red">Error: ${e.message}</p>`;
    }
}

async function generateListing(roomId, platform) {
    const resultDiv = document.getElementById('listing-result');
    resultDiv.innerHTML = `<p>Generating ${platform} listing for room #${roomId}...</p>`;

    try {
        const res = await fetch(`${API_BASE}/admin/listings/generate?room_id=${roomId}&platform=${platform}`, {
            method: 'POST',
        });
        const data = await res.json();
        resultDiv.innerHTML = `
            <div class="panel">
                <h3>${platform} Listing — Room #${roomId}</h3>
                <div style="white-space:pre-wrap;background:#f9fafb;padding:1rem;border-radius:8px;
                    border:1px solid #e5e7eb;margin-top:0.5rem">${data.content}</div>
                <button class="btn btn-secondary" style="margin-top:0.75rem"
                    onclick="navigator.clipboard.writeText(this.parentElement.querySelector('div').textContent)">
                    Copy to Clipboard
                </button>
            </div>
        `;
    } catch (e) {
        resultDiv.innerHTML = `<p style="color:red">Error: ${e.message}</p>`;
    }
}


// ── Agent Chat ──

async function sendChatMessage() {
    const input = document.getElementById('chat-input');
    const messages = document.getElementById('chat-messages');
    const msg = input.value.trim();
    if (!msg) return;

    // Show user message
    messages.innerHTML += `<div class="chat-message user">${escapeHtml(msg)}</div>`;
    input.value = '';
    messages.scrollTop = messages.scrollHeight;

    // Show typing indicator
    messages.innerHTML += `<div class="chat-message agent" id="typing">Thinking...</div>`;
    messages.scrollTop = messages.scrollHeight;

    try {
        const res = await fetch(`${API_BASE}/admin/agent/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: msg }),
        });
        const data = await res.json();

        document.getElementById('typing')?.remove();
        messages.innerHTML += `<div class="chat-message agent">${escapeHtml(data.response)}</div>`;
    } catch (e) {
        document.getElementById('typing')?.remove();
        messages.innerHTML += `<div class="chat-message agent" style="color:red">Error: ${e.message}</div>`;
    }

    messages.scrollTop = messages.scrollHeight;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML.replace(/\n/g, '<br>');
}

function handleChatKeypress(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendChatMessage();
    }
}


// ── Weekly Report ──

async function generateReport() {
    const resultDiv = document.getElementById('report-result');
    resultDiv.innerHTML = '<p>Generating weekly report...</p>';

    try {
        const res = await fetch(`${API_BASE}/admin/reports/weekly`);
        const data = await res.json();
        resultDiv.innerHTML = `
            <div class="panel">
                <h3>Weekly Property Report</h3>
                <div style="white-space:pre-wrap">${data.report}</div>
            </div>
        `;
    } catch (e) {
        resultDiv.innerHTML = `<p style="color:red">Error: ${e.message}</p>`;
    }
}


// ── Init ──

document.addEventListener('DOMContentLoaded', () => {
    loadGallery();
    loadRooms();
    loadDashboard();
});
