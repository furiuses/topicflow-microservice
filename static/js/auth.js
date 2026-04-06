const { reactive } = Vue;

function normalizeRole(role) {
    return role === 'commenter' ? 'user' : role;
}

const authStore = reactive({
    user: null,
    token: null,
    isAuthenticated: false,

    init() {
        this.token = localStorage.getItem('access_token');
        const userStr = localStorage.getItem('user');
        if (userStr) {
            const parsedUser = JSON.parse(userStr);
            if (parsedUser?.role) {
                parsedUser.role = normalizeRole(parsedUser.role);
            }
            this.user = parsedUser;
            this.isAuthenticated = !!this.token;
        }
    },

    login(token, user) {
        const normalizedUser = { ...user, role: normalizeRole(user.role) };
        this.token = token;
        this.user = normalizedUser;
        this.isAuthenticated = true;
        localStorage.setItem('access_token', token);
        localStorage.setItem('user', JSON.stringify(normalizedUser));
        localStorage.setItem('user_id', String(normalizedUser.id));
        localStorage.setItem('role', normalizedUser.role);
    },

    logout() {
        this.token = null;
        this.user = null;
        this.isAuthenticated = false;
        localStorage.removeItem('access_token');
        localStorage.removeItem('user');
        localStorage.removeItem('user_id');
        localStorage.removeItem('role');
    },

    getRole() {
        return normalizeRole(this.user?.role || null);
    },

    getUserId() {
        return this.user?.id || null;
    },

    isAdmin() {
        return this.getRole() === 'admin';
    },

    canManageCategories() {
        return this.isAdmin();
    },

    canManagePosts() {
        return ['admin', 'writer'].includes(this.getRole());
    },

    canEditPost(authorId) {
        const role = this.getRole();
        const userId = this.getUserId();
        if (role === 'admin') {
            return true;
        }
        return role === 'writer' && String(authorId) === String(userId);
    },

    canDeletePost(authorId) {
        const role = this.getRole();
        const userId = this.getUserId();
        if (role === 'admin') {
            return true;
        }
        return role === 'writer' && String(authorId) === String(userId);
    },

    canComment() {
        return this.isAuthenticated;
    },

    canEditComment() {
        return this.getRole() === 'admin';
    },

    canDeleteComment(authorId) {
        const role = this.getRole();
        const userId = this.getUserId();
        if (role === 'admin') {
            return true;
        }
        return String(authorId) === String(userId);
    }
});

authStore.init();
