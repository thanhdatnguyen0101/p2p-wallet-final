const GATEWAY = "";
const USER_SERVICE = GATEWAY;
const WALLET_SERVICE = GATEWAY;
const TRANSFER_SERVICE = GATEWAY;
const APP_CONFIG = window.APP_CONFIG || { wsUrl: "ws://localhost:8003/ws/notifications", mailUrl: "http://localhost:9000/inbox" };

const TOKEN_KEY = "p2p_token";
const ADMIN_SESSION_KEY = "p2p_admin_session";

let authToken = sessionStorage.getItem(TOKEN_KEY);
let currentUserId = null;
let currentUserWalletId = null;
let activeTransactionId = null;
let otpCountdownTimer = null;
let notificationSocket = null;
let socketRetryTimer = null;

function newIdempotencyKey() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return "k-" + Date.now().toString(16) + "-" + Math.random().toString(16).slice(2);
}

async function requestToken(username, password) {
    const form = new URLSearchParams({ username, password });
    const res = await fetch(`${USER_SERVICE}/api/auth/token`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: form,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
        const messages = { "Incorrect username or password": "Sai tên đăng nhập hoặc mật khẩu!", "Inactive user": "Tài khoản đã bị khoá" };
        throw new Error(messages[data.error] || data.error || "Đăng nhập thất bại");
    }
    return data.access_token;
}

function connectNotifications() {
    if (!authToken) return;
    if (notificationSocket && notificationSocket.readyState <= 1) return;
    try {
        notificationSocket = new WebSocket(`${APP_CONFIG.wsUrl}?token=${encodeURIComponent(authToken)}`);
    } catch (err) {
        return;
    }
    notificationSocket.onmessage = async (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === "transfer_received") {
            showToast(`Bạn vừa nhận ${Number(msg.amount).toLocaleString("vi-VN")} VND từ ${msg.from} (GD #${msg.transaction_id})`, "success", 6000);
            await loadDashboardData();
        } else if (msg.type === "transfer_sent") {
            await loadDashboardData();
        }
    };
    notificationSocket.onclose = () => {
        notificationSocket = null;
        if (authToken) {
            clearTimeout(socketRetryTimer);
            socketRetryTimer = setTimeout(connectNotifications, 5000);
        }
    };
}

function disconnectNotifications() {
    clearTimeout(socketRetryTimer);
    if (notificationSocket) {
        const ws = notificationSocket;
        notificationSocket = null;
        ws.onclose = null;
        ws.close();
    }
}

async function apiCall(baseUrl, path, method = "GET", body = null, extraHeaders = {}) {
    const headers = { "Content-Type": "application/json", ...extraHeaders };
    if (authToken) headers["Authorization"] = `Bearer ${authToken}`;
    const options = { method, headers };
    if (body) options.body = JSON.stringify(body);
    const res = await fetch(baseUrl + path, options);
    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && authToken) {
        clearSession();
        showDashboard(false);
        showToast("Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.", "warning", 4000);
    }
    if (!res.ok) throw new Error(data.error || data.detail || "Có lỗi xảy ra");
    return data;
}

function clearSession() {
    disconnectNotifications();
    authToken = null;
    currentUserId = null;
    currentUserWalletId = null;
    sessionStorage.removeItem(TOKEN_KEY);
}

function showDashboard(visible) {
    document.getElementById("loginView").classList.toggle("d-none", visible);
    document.getElementById("dashboardView").classList.toggle("d-none", !visible);
    const userInfo = document.getElementById("userInfo");
    userInfo.classList.toggle("d-none", !visible);
    userInfo.classList.toggle("d-flex", visible);
}

async function enterDashboard(user) {
    currentUserId = user.id;
    document.getElementById("navUsername").textContent = user.username;
    document.getElementById("profileName").textContent = user.username;
    showDashboard(true);
    connectNotifications();
    await loadDashboardData();
}

async function restoreSession() {
    if (!authToken) return;
    try {
        const user = await apiCall(USER_SERVICE, "/api/users/me");
        if (user.role === "admin") {
            window.location.href = "/admin";
            return;
        }
        await enterDashboard(user);
    } catch (err) {
        clearSession();
    }
}

// 1. Đăng Nhập (USER_SERVICE 8001)
async function handleLogin(e) {
    e.preventDefault();
    const username = document.getElementById("loginUser").value.trim();
    const password = document.getElementById("loginPass").value.trim();
    document.getElementById("loginError").textContent = "";

    try {
        const token = await requestToken(username, password);
        authToken = token;
        const user = await apiCall(USER_SERVICE, "/api/users/me");

        if (user.role === "admin") {
            authToken = null;
            sessionStorage.setItem(ADMIN_SESSION_KEY, JSON.stringify({ username: user.username, token }));
            window.location.href = "/admin";
            return;
        }

        sessionStorage.setItem(TOKEN_KEY, authToken);
        showToast(`Chào mừng ${user.full_name || user.username} quay trở lại!`, "success", 3000);
        await enterDashboard(user);
    } catch (err) {
        document.getElementById("loginError").textContent = err.message;
    }
}

// 2. Đăng Ký (USER_SERVICE 8001)
async function handleRegister(e) {
    e.preventDefault();
    const username = document.getElementById("regUser").value.trim();
    const email = document.getElementById("regEmail").value.trim();
    const password = document.getElementById("regPass").value.trim();
    document.getElementById("regError").textContent = "";

    try {
        await apiCall(USER_SERVICE, "/api/auth/register", "POST", { username, email, password });
        
        showToast("Đăng ký tài khoản thành công! Tặng ngay 1,000,000 VND vào ví.", "success", 4000);
        document.getElementById("registerForm").reset();

        switchTab('login');
        document.getElementById("loginUser").value = username;
    } catch (err) {
        document.getElementById("regError").textContent = err.message;
    }
}

// 3. Tra cứu Ví (WALLET_SERVICE 8002)
async function lookupReceiver() {
    const rid = document.getElementById("receiverWalletId").value;
    const infoDiv = document.getElementById("receiverInfo");
    infoDiv.textContent = "";
    if (!rid) return;
    try {
        const wallet = await apiCall(WALLET_SERVICE, `/api/wallets/${rid}`);
        infoDiv.textContent = `Người nhận: ${wallet.username} (Ví #${wallet.id})`;
        infoDiv.className = "form-text mt-1 text-success fw-semibold";
    } catch (err) {
        infoDiv.textContent = err.message || "Không tìm thấy ví";
        infoDiv.className = "form-text mt-1 text-danger fw-semibold";
    }
}

// 4. Tải Số Dư & Lịch Sử (WALLET_SERVICE 8002 & TRANSFER_SERVICE 8000)
async function loadDashboardData() {
    if (!currentUserId) return;
    try {
        const myWallet = await apiCall(WALLET_SERVICE, "/api/wallets/me").catch(() => null);
        if (myWallet) {
            currentUserWalletId = myWallet.id;
            document.getElementById("userBalance").textContent = Number(myWallet.balance).toLocaleString("vi-VN") + " " + myWallet.currency;
            document.getElementById("profileWalletId").textContent = "#" + myWallet.id;
        } else {
            currentUserWalletId = null;
            document.getElementById("userBalance").textContent = "0 VND";
            document.getElementById("profileWalletId").textContent = "#--";
        }

        const txs = await apiCall(TRANSFER_SERVICE, "/api/transactions");
        const myTxs = txs.slice().reverse();

        const tbody = document.getElementById("transactionHistoryTable");
        tbody.innerHTML = myTxs.length ? "" : '<tr><td colspan="5" class="text-center py-3 text-muted">Chưa có giao dịch nào</td></tr>';

        myTxs.forEach(t => {
            const isSender = t.sender_wallet_id === currentUserWalletId;
            const typeBadge = isSender 
                ? '<span class="text-danger fw-bold"><i class="bi bi-arrow-up-right-circle"></i> Chuyển đi</span>' 
                : '<span class="text-success fw-bold"><i class="bi bi-arrow-down-left-circle"></i> Nhận tiền</span>';
            
            const statusBadge = t.status === 'SUCCESS' ? '<span class="badge-status badge-success">Thành công</span>'
                : t.status === 'PENDING' ? `
                    <span class="badge-status badge-pending">Chờ OTP</span>
                    <button class="btn btn-sm btn-warning py-0 px-2 ms-1 fw-bold" onclick="showOtpModal(${t.id}, '${t.created_at}')">
                        <i class="bi bi-key"></i> Nhập OTP
                    </button>
                `
                : t.status === 'PROCESSING' ? '<span class="badge-status badge-pending">Đang xử lý</span>'
                : `<span class="badge-status badge-failed" title="${t.failure_reason || ''}">Thất bại</span>`;

            tbody.innerHTML += `
                <tr>
                    <td><strong>#${t.id}</strong></td>
                    <td>${typeBadge}</td>
                    <td class="${isSender ? 'text-danger' : 'text-success'} fw-bold">
                        ${isSender ? '-' : '+'}${Number(t.amount).toLocaleString("vi-VN")} VND
                    </td>
                    <td>${statusBadge}</td>
                    <td class="small text-muted">${t.created_at}</td>
                </tr>
            `;
        });
    } catch (err) {
        console.error("Lỗi tải dashboard:", err);
    }
}

// 5. Tạo chuyển tiền (TRANSFER_SERVICE 8000)
async function initiateTransfer(e) {
    e.preventDefault();
    document.getElementById("transferError").textContent = "";
    const receiverId = parseInt(document.getElementById("receiverWalletId").value);
    const amount = parseInt(document.getElementById("transferAmount").value);
    const submitBtn = document.querySelector("#transferForm button[type=submit]");
    const body = { sender_wallet_id: currentUserWalletId, receiver_wallet_id: receiverId, amount: amount };
    const signature = JSON.stringify(body);
    if (!window.pendingTransfer || window.pendingTransfer.signature !== signature) {
        window.pendingTransfer = { signature, key: newIdempotencyKey() };
    }

    submitBtn.disabled = true;
    try {
        const res = await apiCall(TRANSFER_SERVICE, "/api/transfers", "POST", body, { "Idempotency-Key": window.pendingTransfer.key });
        window.pendingTransfer = null;
        if (res.demo_otp) console.log(`OTP demo cho giao dịch #${res.transaction_id}:`, res.demo_otp);
        showOtpModal(res.transaction_id, res.created_at);
        await loadDashboardData();
    } catch (err) {
        if (!/không phản hồi|khả dụng|Failed to fetch/i.test(err.message)) window.pendingTransfer = null;
        document.getElementById("transferError").textContent = err.message;
    } finally {
        submitBtn.disabled = false;
    }
}

// 6. Xác nhận OTP (TRANSFER_SERVICE 8000)
async function confirmOTP() {
    const digits = Array.from(document.querySelectorAll('.otp-digit')).map(i => i.value).join('');
    document.getElementById("otpError").textContent = "";

    if (digits.length < 6) {
        document.getElementById("otpError").textContent = "Vui lòng nhập đủ 6 chữ số OTP";
        return;
    }

    try {
        await apiCall(TRANSFER_SERVICE, `/api/transfers/${activeTransactionId}/confirm`, "POST", { code: digits }, { "Idempotency-Key": newIdempotencyKey() });
        
        closeOtpModal();
        showToast("Giao dịch thanh toán thành công!", "success", 3500);
        document.getElementById("transferForm").reset();
        document.getElementById("receiverInfo").textContent = "";
        await loadDashboardData();
    } catch (err) {
        document.getElementById("otpError").textContent = err.message;
    }
}

// --- QUẢN LÝ QUÊN MẬT KHẨU ---
function openForgotPasswordModal(e) {
    if (e) e.preventDefault();
    document.getElementById("forgotEmailInput").value = "";
    document.getElementById("forgotOtpInput").value = "";
    document.getElementById("forgotNewPasswordInput").value = "";
    document.getElementById("forgotStep1Error").textContent = "";
    document.getElementById("forgotStep2Error").textContent = "";

    document.getElementById("forgotStep1").classList.remove("d-none");
    document.getElementById("forgotStep2").classList.add("d-none");

    const modalEl = document.getElementById("forgotPasswordModal");
    if (modalEl) {
        modalEl.classList.add('show');
        modalEl.style.display = 'block';
        modalEl.removeAttribute('aria-hidden');

        if (!document.querySelector('.modal-backdrop')) {
            const backdrop = document.createElement('div');
            backdrop.className = 'modal-backdrop fade show';
            document.body.appendChild(backdrop);
        }
    }
}

function closeForgotPasswordModal() {
    const modalEl = document.getElementById("forgotPasswordModal");
    if (modalEl) {
        modalEl.classList.remove('show');
        modalEl.style.display = 'none';
        modalEl.setAttribute('aria-hidden', 'true');

        const backdrop = document.querySelector('.modal-backdrop');
        if (backdrop) backdrop.remove();
    }
}

async function handleSendForgotOTP() {
    const email = document.getElementById("forgotEmailInput").value.trim();
    const errDiv = document.getElementById("forgotStep1Error");
    errDiv.textContent = "";

    if (!email) {
        errDiv.textContent = "Vui lòng nhập Email!";
        return;
    }

    try {
        const res = await apiCall(USER_SERVICE, "/api/auth/forgot-password", "POST", { email });
        showToast(res.message, "success", 4500);

        document.getElementById("forgotStep1").classList.add("d-none");
        document.getElementById("forgotStep2").classList.remove("d-none");
    } catch (err) {
        errDiv.textContent = err.message;
    }
}

async function handleResetPassword() {
    const email = document.getElementById("forgotEmailInput").value.trim();
    const otp_code = document.getElementById("forgotOtpInput").value.trim();
    const new_password = document.getElementById("forgotNewPasswordInput").value.trim();
    const errDiv = document.getElementById("forgotStep2Error");
    errDiv.textContent = "";

    if (!otp_code || !new_password) {
        errDiv.textContent = "Vui lòng nhập đầy đủ mã OTP và mật khẩu mới!";
        return;
    }

    try {
        await apiCall(USER_SERVICE, "/api/auth/reset-password", "POST", {
            email,
            otp_code,
            new_password
        });

        closeForgotPasswordModal();
        showToast("Đặt lại mật khẩu thành công! Hãy đăng nhập lại.", "success", 4000);

        switchTab('login');
        document.getElementById("loginPass").value = "";
    } catch (err) {
        errDiv.textContent = err.message;
    }
}

// --- QUẢN LÝ BỘ ĐẾM NGƯỜI THỜI GIAN THEO THỰC TẾ ---
function startOtpTimer(remainingSeconds) {
    clearInterval(otpCountdownTimer);
    let remaining = remainingSeconds;
    const timerDisplay = document.getElementById("otpTimer");
    const errEl = document.getElementById("otpError");

    function update() {
        if (remaining <= 0) {
            clearInterval(otpCountdownTimer);
            if (timerDisplay) timerDisplay.textContent = "00:00";
            if (errEl) errEl.textContent = "Mã OTP đã hết hạn!";
            document.querySelectorAll('.otp-digit').forEach(i => i.disabled = true);
            return;
        }

        const minutes = String(Math.floor(remaining / 60)).padStart(2, '0');
        const seconds = String(remaining % 60).padStart(2, '0');
        if (timerDisplay) {
            timerDisplay.textContent = `${minutes}:${seconds}`;
        }
        remaining--;
    }

    update();
    if (remaining > 0) {
        otpCountdownTimer = setInterval(update, 1000);
    }
}

function showOtpModal(txId, createdAtStr = null) {
    activeTransactionId = txId;

    document.querySelectorAll('.otp-digit').forEach(i => {
        i.value = '';
        i.disabled = false;
    });
    const errEl = document.getElementById("otpError");
    if (errEl) errEl.textContent = "";

    let remainingSeconds = 300;
    if (createdAtStr) {
        const txTime = new Date(createdAtStr.replace(" ", "T")).getTime();        
        const now = Date.now();
        const elapsedSeconds = Math.floor((now - txTime) / 1000);
        remainingSeconds = 300 - elapsedSeconds;
    }

    startOtpTimer(remainingSeconds);

    const modalEl = document.getElementById('otpModal');
    if (modalEl) {
        modalEl.classList.add('show');
        modalEl.style.display = 'block';
        modalEl.removeAttribute('aria-hidden');

        if (!document.querySelector('.modal-backdrop')) {
            const backdrop = document.createElement('div');
            backdrop.className = 'modal-backdrop fade show';
            document.body.appendChild(backdrop);
        }
    }
}

function closeOtpModal() {
    clearInterval(otpCountdownTimer);

    const modalEl = document.getElementById('otpModal');
    if (modalEl) {
        modalEl.classList.remove('show');
        modalEl.style.display = 'none';
        modalEl.setAttribute('aria-hidden', 'true');

        const backdrop = document.querySelector('.modal-backdrop');
        if (backdrop) backdrop.remove();
    }
}

async function logout() {
    clearInterval(otpCountdownTimer);
    clearSession();
    showDashboard(false);

    document.getElementById("userBalance").textContent = "0 VND";
    document.getElementById("profileWalletId").textContent = "#--";
    document.getElementById("profileName").textContent = "--";
    document.getElementById("loginForm").reset();
}

function switchTab(type) {
    const loginTab = document.getElementById('login-tab');
    const registerTab = document.getElementById('register-tab');
    const loginPanel = document.getElementById('login-panel');
    const registerPanel = document.getElementById('register-panel');

    if (!loginTab || !registerTab || !loginPanel || !registerPanel) return;

    if (type === 'register') {
        loginTab.className = 'btn btn-outline-primary w-50 fw-bold py-2';
        registerTab.className = 'btn btn-primary w-50 fw-bold py-2';
        loginPanel.classList.add('d-none');
        registerPanel.classList.remove('d-none');
    } else {
        loginTab.className = 'btn btn-primary w-50 fw-bold py-2';
        registerTab.className = 'btn btn-outline-primary w-50 fw-bold py-2';
        registerPanel.classList.add('d-none');
        loginPanel.classList.remove('d-none');
    }
}

function showToast(message, type = 'success', duration = 3500) {
    let container = document.getElementById('toastContainer');
    if (!container) {
        container = document.createElement('div');
        container.id = 'toastContainer';
        container.className = 'toast-container position-fixed top-0 end-0 p-3';
        container.style.zIndex = '1090';
        document.body.appendChild(container);
    }

    const iconMap = {
        success: 'bi-check-circle-fill text-success',
        danger: 'bi-x-circle-fill text-danger',
        warning: 'bi-exclamation-triangle-fill text-warning'
    };

    const toast = document.createElement('div');
    toast.className = `custom-toast toast-${type} p-3 d-flex align-items-center justify-content-between`;
    
    toast.innerHTML = `
        <div class="d-flex align-items-center gap-2">
            <i class="bi ${iconMap[type] || iconMap.success} fs-5"></i>
            <span class="fw-semibold text-dark small">${message}</span>
        </div>
        <button type="button" class="btn-close ms-2 btn-close-sm" onclick="this.parentElement.remove()"></button>
        <div class="toast-progress">
            <div class="toast-progress-bar" style="width: 100%; transition: width ${duration}ms linear;"></div>
        </div>
    `;

    container.appendChild(toast);

    setTimeout(() => {
        const progressBar = toast.querySelector('.toast-progress-bar');
        if (progressBar) progressBar.style.width = '0%';
    }, 20);

    setTimeout(() => {
        toast.style.animation = 'slideOutRight 0.3s ease forwards';
        setTimeout(() => toast.remove(), 300);
    }, duration);
}

// Bổ sung gán hàm toàn cục cho window
window.switchTab = switchTab;
window.showOtpModal = showOtpModal;
window.closeOtpModal = closeOtpModal;
window.handleLogin = handleLogin;
window.handleRegister = handleRegister;
window.logout = logout;
window.lookupReceiver = lookupReceiver;
window.initiateTransfer = initiateTransfer;
window.confirmOTP = confirmOTP;
window.loadDashboardData = loadDashboardData;
window.openForgotPasswordModal = openForgotPasswordModal;
window.closeForgotPasswordModal = closeForgotPasswordModal;
window.handleSendForgotOTP = handleSendForgotOTP;
window.handleResetPassword = handleResetPassword;

// Tự động chuyển focus giữa 6 ô OTP
document.addEventListener("DOMContentLoaded", () => {
    const inbox = document.getElementById("mailInboxLink");
    if (inbox) inbox.href = APP_CONFIG.mailUrl;
    restoreSession();
    document.querySelectorAll('.otp-digit').forEach((input, index, inputs) => {
        input.addEventListener('keyup', (e) => {
            if (e.key >= '0' && e.key <= '9') {
                if (index < inputs.length - 1) inputs[index + 1].focus();
            } else if (e.key === 'Backspace') {
                if (index > 0) inputs[index - 1].focus();
            }
        });
    });
});