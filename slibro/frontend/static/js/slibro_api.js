/**
 * S-liBro Django REST API Integration Layer
 * Replaces mock localStorage/in-memory actions with CSRF-protected backend calls.
 */
function getCookie(name) {
    if (!document.cookie) return '';
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return decodeURIComponent(parts.pop().split(';').shift());
    return '';
}
window.getCookie = getCookie;

function getCsrfToken() {
    const cookieToken = getCookie('csrftoken');
    if (cookieToken) return cookieToken;
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && meta.content && meta.content !== 'NOTPROVIDED') return meta.content;
    const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : '';
}
window.getCsrfToken = getCsrfToken;

(function () {

    async function apiFetch(url, options = {}) {
        const headers = Object.assign(
            {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken(),
            },
            options.headers || {}
        );
        const resp = await fetch(url, Object.assign({ credentials: 'same-origin' }, options, { headers }));
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) {
            const errMsg = data.error || data.detail || (data.errors ? JSON.stringify(data.errors) : 'Request failed');
            throw new Error(errMsg);
        }
        return data;
    }

    window.SliBroAPI = {
        fetch: apiFetch,
        getMe: () => apiFetch('/api/auth/me/'),
        login: (email, password, role, rememberMe) =>
            apiFetch('/api/auth/login/', {
                method: 'POST',
                body: JSON.stringify({ email, password, role, remember_me: rememberMe }),
            }),
        register: (payload) =>
            apiFetch('/api/auth/register/', {
                method: 'POST',
                body: JSON.stringify(payload),
            }),
        logout: () => apiFetch('/api/auth/logout/', { method: 'POST' }),
        getBooks: (q = '', category = '', course = '') => {
            const params = new URLSearchParams();
            if (q) params.set('q', q);
            if (category) params.set('category', category);
            if (course) params.set('course', course);
            return apiFetch(`/api/books/?${params.toString()}`);
        },
        borrowBook: (bookId, durationDays = 14) =>
            apiFetch('/api/circulation/loans/', {
                method: 'POST',
                body: JSON.stringify({ book_id: bookId, duration_days: durationDays }),
            }),
        renewLoan: (loanId) =>
            apiFetch(`/api/circulation/loans/${loanId}/renew/`, { method: 'POST' }),
        returnLoan: (loanId) =>
            apiFetch(`/api/circulation/loans/${loanId}/return/`, { method: 'POST' }),
        reserveBook: (bookId, requestedDays = 14) =>
            apiFetch('/api/circulation/reservations/', {
                method: 'POST',
                body: JSON.stringify({ book_id: bookId, requested_days: requestedDays }),
            }),
        getMyLoans: () => apiFetch('/api/circulation/loans/my/'),
        getNotifications: () => apiFetch('/api/notifications/'),
        askLibroAI: (message) =>
            apiFetch('/api/ai/chat/', {
                method: 'POST',
                body: JSON.stringify({ message }),
            }),
        getRecommendations: () => apiFetch('/api/ai/recommendations/'),
        getAnalytics: () => apiFetch('/api/analytics/dashboard/'),
    };

    // Hydrate session on page load
    document.addEventListener('DOMContentLoaded', async () => {
        try {
            const res = await window.SliBroAPI.getMe();
            if (res && res.user && typeof window.completeLogin === 'function') {
                window.currentBackendUser = res.user;
            }
        } catch (_) {
            // Not logged in; stay on public view
        }
    });
})();

    // --- Cover Image Preview & Removal ---
    window.previewNewBookCover = function (event) {
        const file = event.target.files && event.target.files[0];
        const box = document.getElementById('newBookCoverPreviewBox');
        const removeBtn = document.getElementById('removeBookCoverBtn');
        if (!file || !box) return;
        const allowed = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'];
        if (!allowed.includes(file.type)) {
            if (window.showToast) window.showToast('Please select a JPG, PNG, or WebP image.', 'error');
            event.target.value = '';
            return;
        }
        if (file.size > 3 * 1024 * 1024) {
            if (window.showToast) window.showToast('Cover image must be under 3 MB.', 'error');
            event.target.value = '';
            return;
        }
        const reader = new FileReader();
        reader.onload = (e) => {
            box.innerHTML = `<img src="${e.target.result}" alt="Cover preview" class="w-full h-full object-cover">`;
            if (removeBtn) removeBtn.classList.remove('hidden');
        };
        reader.readAsDataURL(file);
    };

    window.clearNewBookCover = function () {
        const input = document.getElementById('newBookCover');
        const box = document.getElementById('newBookCoverPreviewBox');
        const removeBtn = document.getElementById('removeBookCoverBtn');
        if (input) input.value = '';
        if (box) box.innerHTML = '<i class="fa-solid fa-image text-slate-400 text-xl"></i>';
        if (removeBtn) removeBtn.classList.add('hidden');
    };

    // --- Auth Mode Switcher & Student Sign Up ---
    window.switchAuthMode = function (mode) {
        const signUpPanel = document.getElementById('studentSignUpPanel');
        const signInBtn = document.getElementById('authModeSignInBtn');
        const signUpBtn = document.getElementById('authModeSignUpBtn');
        if (!signUpPanel) return;
        if (mode === 'signup') {
            signUpPanel.classList.remove('hidden');
            signUpPanel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            if (signUpBtn) signUpBtn.className = 'px-3 py-1 rounded-lg bg-[#FF6B00] text-white cursor-pointer transition';
            if (signInBtn) signInBtn.className = 'px-3 py-1 rounded-lg text-slate-600 dark:text-slate-300 cursor-pointer transition';
        } else {
            signUpPanel.classList.add('hidden');
            if (signInBtn) signInBtn.className = 'px-3 py-1 rounded-lg bg-[#FF6B00] text-white cursor-pointer transition';
            if (signUpBtn) signUpBtn.className = 'px-3 py-1 rounded-lg text-slate-600 dark:text-slate-300 cursor-pointer transition';
        }
    };

    window.handleStudentSignUp = async function (e) {
        e.preventDefault();
        const fullName = (document.getElementById('regFullName')?.value || '').trim();
        const parts = fullName.split(/\s+/);
        const first_name = parts[0] || 'Student';
        const last_name = parts.slice(1).join(' ') || 'User';
        const student_id = (document.getElementById('regStudentId')?.value || '').trim();
        const email = (document.getElementById('regEmail')?.value || '').trim();
        const phone = (document.getElementById('regPhone')?.value || '').trim();
        const department = document.getElementById('regDepartment')?.value || 'CSE';
        const program = (document.getElementById('regProgram')?.value || 'B.Sc. in CSE').trim();
        const batch = (document.getElementById('regBatch')?.value || '').trim();
        const password = document.getElementById('regPassword')?.value || '';
        const confirm = document.getElementById('regConfirmPassword')?.value || '';

        if (password !== confirm) {
            if (window.showToast) window.showToast('Passwords do not match.', 'error');
            return;
        }
        const btn = document.getElementById('regSubmitBtn');
        if (btn) { btn.disabled = true; btn.textContent = 'Creating Account...'; }
        try {
            await window.SliBroAPI.register({
                first_name, last_name, student_id, email, phone,
                department, program, batch, password,
            });
            if (window.showToast) window.showToast('Account created! You can now sign in.', 'success');
            window.switchAuthMode('signin');
        } catch (err) {
            if (window.showToast) window.showToast(err.message || 'Registration failed.', 'error');
        } finally {
            if (btn) { btn.disabled = false; btn.textContent = 'Create Student Account'; }
        }
    };

    // --- Real Backend Add Book with Cover Upload ---
    const origSubmitNewBook = window.submitNewBook;
    window.submitNewBook = async function (e) {
        e.preventDefault();
        const formData = new FormData();
        formData.append('title', document.getElementById('newBookTitle')?.value || '');
        formData.append('authors', document.getElementById('newBookAuthor')?.value || '');
        formData.append('isbn', document.getElementById('newBookIsbn')?.value || '');
        formData.append('course_code', document.getElementById('newBookCourse')?.value || '');
        formData.append('copies', document.getElementById('newBookCopies')?.value || '1');
        formData.append('category', document.getElementById('newBookCategory')?.value || 'General Knowledge');
        formData.append('publisher', document.getElementById('newBookPublisher')?.value || '');
        formData.append('published_year', document.getElementById('newBookYear')?.value || '');
        formData.append('edition', document.getElementById('newBookEdition')?.value || '');
        formData.append('language', document.getElementById('newBookLanguage')?.value || 'English');
        formData.append('shelf_location', document.getElementById('newBookShelf')?.value || '');
        formData.append('department', document.getElementById('newBookDept')?.value || '');
        formData.append('tags', document.getElementById('newBookTags')?.value || '');
        formData.append('description', document.getElementById('newBookDesc')?.value || '');
        const coverFile = document.getElementById('newBookCover')?.files?.[0];
        if (coverFile) formData.append('cover_image', coverFile);

        try {
            const resp = await fetch('/api/books/', {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'X-CSRFToken': getCsrfToken() },
                body: formData,
            });
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok) throw new Error(data.error || data.detail || 'Could not save book');
            const appState = (typeof state !== 'undefined') ? state : window.state;
            if (data.book && appState && Array.isArray(appState.books)) {
                const b = data.book;
                appState.books.unshift({
                    id: String(b.id),
                    title: b.title,
                    author: (b.authors && b.authors.length) ? b.authors.map(a => a.name).join(', ') : (document.getElementById('newBookAuthor')?.value || 'Unknown'),
                    isbn: b.isbn,
                    courseCode: (b.courses && b.courses.length) ? b.courses[0].code : (document.getElementById('newBookCourse')?.value || 'GEN').toUpperCase(),
                    category: b.category ? b.category.name : (document.getElementById('newBookCategory')?.value || 'General'),
                    totalCopies: b.total_copies || 1,
                    availableCopies: b.available_copies || 1,
                    cover_image: b.cover_image || null,
                    coverColor: 'bg-gradient-to-br from-[#9f1239] to-[#be123c]',
                    borrowsB: b.borrow_count || 0,
                    reservesR: b.reserve_count || 0,
                    surveyS: b.survey_votes || 0,
                    searchesQ: b.search_hits || 0,
                    demandScore: b.demand_score || 0,
                });
                if (typeof window.renderAllViews === 'function') window.renderAllViews();
            }
            if (window.showToast) window.showToast(`Added "${data.book.title}" to S-liBro catalog!`, 'success');
            if (typeof window.closeAddBookModal === 'function') window.closeAddBookModal();
        } catch (err) {
            if (typeof origSubmitNewBook === 'function' && err.message.includes('Authentication')) {
                origSubmitNewBook(e);
            } else if (window.showToast) {
                window.showToast(err.message, 'error');
            }
        }
    };
