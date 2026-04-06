const API_BASE = '';

const api = {
    async login(username, password) {
        const response = await fetch(`${API_BASE}/api/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password })
        });

        const data = await this._readJsonSafely(response);
        if (!response.ok) {
            throw new Error(data.error || data.msg || data.message || 'Login failed');
        }
        return data;
    },

    async register(payload) {
        const response = await fetch(`${API_BASE}/api/register`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        const data = await this._readJsonSafely(response);
        if (!response.ok) {
            throw new Error(data.error || data.msg || data.message || 'Registration failed');
        }
        return data;
    },

    async getCategories() {
        const response = await fetch(`${API_BASE}/api/categories`);
        const data = await this._readJsonSafely(response);
        if (!response.ok) {
            throw new Error(data.error || data.msg || data.message || 'Categories load failed');
        }
        return data;
    },

    async getCategory(id) {
        const response = await fetch(`${API_BASE}/api/categories/${id}`);
        const data = await this._readJsonSafely(response);
        if (!response.ok) {
            throw new Error(data.error || data.msg || data.message || 'Category not found');
        }
        return data;
    },

    async createCategory(name) {
        return this._authRequest(`${API_BASE}/api/categories`, {
            method: 'POST',
            body: JSON.stringify({ name })
        });
    },

    async updateCategory(id, name) {
        return this._authRequest(`${API_BASE}/api/categories/${id}`, {
            method: 'PUT',
            body: JSON.stringify({ name })
        });
    },

    async deleteCategory(id) {
        return this._authRequest(`${API_BASE}/api/categories/${id}`, {
            method: 'DELETE'
        });
    },

    async getPosts(categoryId = null) {
        const url = categoryId
            ? `${API_BASE}/api/posts?category_id=${categoryId}`
            : `${API_BASE}/api/posts`;

        const response = await fetch(url);
        const data = await this._readJsonSafely(response);
        if (!response.ok) {
            throw new Error(data.error || data.msg || data.message || 'Posts load failed');
        }
        return data;
    },

    async getPost(id) {
        const token = localStorage.getItem('access_token');
        const headers = token ? { Authorization: `Bearer ${token}` } : {};
        const response = await fetch(`${API_BASE}/api/posts/${id}`, { headers });
        const data = await this._readJsonSafely(response);
        if (!response.ok) {
            throw new Error(data.error || data.msg || data.message || 'Post not found');
        }
        return data;
    },

    async getTopicAnalytics(categoryId = null) {
        const suffix = categoryId ? `?category_id=${categoryId}` : '';
        return this._authRequest(`${API_BASE}/api/analytics/topics${suffix}`, {
            method: 'GET'
        });
    },

    async createPost(data) {
        return this._authRequest(`${API_BASE}/api/posts`, {
            method: 'POST',
            body: JSON.stringify(data)
        });
    },

    async updatePost(id, data) {
        return this._authRequest(`${API_BASE}/api/posts/${id}`, {
            method: 'PUT',
            body: JSON.stringify(data)
        });
    },

    async deletePost(id) {
        return this._authRequest(`${API_BASE}/api/posts/${id}`, {
            method: 'DELETE'
        });
    },

    async createComment(postId, text) {
        return this._authRequest(`${API_BASE}/api/posts/${postId}/comments`, {
            method: 'POST',
            body: JSON.stringify({ text })
        });
    },

    async updateComment(id, text) {
        return this._authRequest(`${API_BASE}/api/comments/${id}`, {
            method: 'PUT',
            body: JSON.stringify({ text })
        });
    },

    async deleteComment(id) {
        return this._authRequest(`${API_BASE}/api/comments/${id}`, {
            method: 'DELETE'
        });
    },

    async _authRequest(url, options = {}) {
        const token = localStorage.getItem('access_token');
        const headers = {
            'Content-Type': 'application/json',
            ...(options.headers || {})
        };

        if (token) {
            headers.Authorization = `Bearer ${token}`;
        }

        const response = await fetch(url, {
            ...options,
            headers
        });

        const data = await this._readJsonSafely(response);
        if (!response.ok) {
            const message = data.error || data.msg || data.message || `Request failed (${response.status})`;
            if (response.status === 401 || response.status === 422) {
                window.dispatchEvent(new CustomEvent('auth-expired', { detail: { message } }));
            }
            throw new Error(message);
        }

        return data;
    },

    async _readJsonSafely(response) {
        const text = await response.text();
        if (!text) {
            return {};
        }
        try {
            return JSON.parse(text);
        } catch (_error) {
            return { message: text.slice(0, 300) };
        }
    }
};
