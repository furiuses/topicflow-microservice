document.addEventListener('DOMContentLoaded', function(){
    const nav = document.getElementById('top-nav');
    if(!nav) return;

    // Функции для проверки прав пользователя (используем явные значения из localStorage)
    function getUserRole() {
        return localStorage.getItem('role') || null;
    }

    function getUserId() {
        return localStorage.getItem('user_id') || null;
    }

    function canManagePosts() {
        const role = getUserRole();
        return ['admin', 'writer'].includes(role);
    }

    function canManageCategories() {
        const role = getUserRole();
        return role === 'admin';
    }

    function canEditPost(authorId) {
        const role = getUserRole();
        const userId = getUserId();
        return role === 'admin' || (role === 'writer' && String(authorId) === String(userId));
    }

    function canComment() {
        return !!localStorage.getItem('access_token');
    }

    // Функция для отправки авторизованных запросов
    async function fetchAuth(url, options = {}) {
        const token = localStorage.getItem('access_token');
        const headers = {
            ...(options.headers || {}),
            'Content-Type': 'application/json'
        };
        if (token) headers['Authorization'] = `Bearer ${token}`;
        return fetch(url, {
            ...options,
            headers
        });
    }

    // Экспортируем функции в глобальную область, чтобы другие скрипты могли их вызывать
    window.getUserRole = getUserRole;
    window.getUserId = getUserId;
    window.canManagePosts = canManagePosts;
    window.canManageCategories = canManageCategories;
    window.canEditPost = canEditPost;
    window.canComment = canComment;
    window.fetchAuth = fetchAuth;

    function buildNav(){
        const token = localStorage.getItem('access_token');
        const username = localStorage.getItem('username');
        nav.innerHTML = '';
        
        // Проверяем, находимся ли мы на странице входа
        const isLoginPage = window.location.pathname === '/login';
        
        if(token && !isLoginPage){
            // logged in: show main links + logout
            const links = [
                { href: '/categories', text: 'Категории' },
                { href: '/posts', text: 'Все посты' }
            ];
            links.forEach((l,i)=>{
                const a = document.createElement('a');
                a.href = l.href;
                a.textContent = l.text;
                nav.appendChild(a);
                if(i < links.length - 1) nav.appendChild(document.createTextNode(' | '));
            });

            nav.appendChild(document.createTextNode(' | '));
            const userA = document.createElement('a');
            userA.href = '#';
            userA.className = 'user-link';
            userA.textContent = username ? `${username} (Выход)` : 'Выход';
            userA.addEventListener('click', function(e){
                e.preventDefault();
                localStorage.removeItem('access_token');
                localStorage.removeItem('username');
                localStorage.removeItem('user_id');
                localStorage.removeItem('role');
                window.location.href = '/login';
            });
            nav.appendChild(userA);
        } else {
            // not logged in: only show login text
            const span = document.createElement('span');
            span.textContent = 'Блог • Вход';
            span.className = 'login-header';
            nav.appendChild(span);
        }
    }

    buildNav();
});
