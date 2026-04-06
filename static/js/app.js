const { createApp, onMounted, onBeforeUnmount, watch, computed } = Vue;
const { createRouter, createWebHashHistory, useRouter, useRoute } = VueRouter;

function formatDate(value) {
    if (!value) return '';
    const d = new Date(value);
    return `${d.toLocaleDateString('ru-RU')} ${d.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' })}`;
}

const TopBar = {
    props: {
        canOpenStats: {
            type: Boolean,
            default: false
        },
        onOpenStats: {
            type: Function,
            default: null
        }
    },
    template: `
        <header class="topbar">
            <div class="brand-block">
                <div class="brand-dot"></div>
                <div>
                    <div class="brand-title">TopicFlow</div>
                    <div class="brand-subtitle">Микросервис обсуждений</div>
                </div>
            </div>
            <div class="topbar-right">
                <span class="role-pill">{{ roleText }}</span>
                <span class="user-pill">{{ authStore.user?.username }}</span>
                <button v-if="canOpenStats" class="ghost-button" @click="openStats">Статистика тем</button>
                <button class="ghost-button" @click="logout">Выход</button>
            </div>
        </header>
    `,
    setup(props) {
        const router = useRouter();
        const roleText = computed(() => {
            const role = authStore.getRole();
            if (role === 'admin') return 'admin';
            if (role === 'writer') return 'writer';
            return 'user';
        });

        const logout = () => {
            authStore.logout();
            router.push('/login');
        };

        const openStats = () => {
            if (typeof props.onOpenStats === 'function') {
                props.onOpenStats();
            }
        };

        return { authStore, roleText, logout, openStats };
    }
};

const LoginPage = {
    template: `
        <div class="login-screen">
            <div class="ambient-shape shape-1"></div>
            <div class="ambient-shape shape-2"></div>
            <div class="login-card">
                <h1>{{ mode === 'login' ? 'Вход в TopicFlow' : 'Регистрация в TopicFlow' }}</h1>
                <p class="login-subtitle">Обсуждения с ролевой модерацией и анализом комментариев</p>

                <div class="auth-switch">
                    <button :class="['switch-btn', { active: mode === 'login' }]" @click="mode = 'login'">Вход</button>
                    <button :class="['switch-btn', { active: mode === 'register' }]" @click="mode = 'register'">Регистрация</button>
                </div>

                <form v-if="mode === 'login'" @submit.prevent="handleLogin">
                    <label class="field-label" for="username">Логин</label>
                    <input id="username" class="field-input" v-model="username" type="text" autocomplete="username" required>

                    <label class="field-label" for="password">Пароль</label>
                    <input id="password" class="field-input" v-model="password" type="password" autocomplete="current-password" required>

                    <button class="primary-button wide-button" type="submit">Войти</button>
                </form>

                <form v-else @submit.prevent="handleRegister">
                    <label class="field-label" for="reg-username">Логин</label>
                    <input id="reg-username" class="field-input" v-model="registerForm.username" type="text" autocomplete="username" required>

                    <label class="field-label" for="reg-email">Email</label>
                    <input id="reg-email" class="field-input" v-model="registerForm.email" type="email" autocomplete="email" required>

                    <label class="field-label" for="reg-password">Пароль</label>
                    <input id="reg-password" class="field-input" v-model="registerForm.password" type="password" autocomplete="new-password" required>

                    <label class="field-label" for="reg-confirm">Повтор пароля</label>
                    <input id="reg-confirm" class="field-input" v-model="registerForm.confirmPassword" type="password" autocomplete="new-password" required>

                    <button class="primary-button wide-button" type="submit">Создать аккаунт</button>
                </form>

                <p class="demo-box">Demo: admin/admin, writer1/123, user1/123</p>
                <p v-if="error" class="error-text">{{ error }}</p>
            </div>
        </div>
    `,
    setup() {
        const router = useRouter();
        const mode = Vue.ref('login');
        const username = Vue.ref('');
        const password = Vue.ref('');
        const error = Vue.ref('');
        const registerForm = Vue.ref({
            username: '',
            email: '',
            password: '',
            confirmPassword: ''
        });

        const handleLogin = async () => {
            error.value = '';
            try {
                const data = await api.login(username.value, password.value);
                authStore.login(data.access_token, data.user);
                router.push('/workspace');
            } catch (err) {
                error.value = err.message || 'Ошибка авторизации';
            }
        };

        const handleRegister = async () => {
            error.value = '';
            const form = registerForm.value;
            if (form.password !== form.confirmPassword) {
                error.value = 'Пароли не совпадают';
                return;
            }
            try {
                const data = await api.register({
                    username: form.username.trim(),
                    email: form.email.trim(),
                    password: form.password
                });
                authStore.login(data.access_token, data.user);
                router.push('/workspace');
            } catch (err) {
                error.value = err.message || 'Ошибка регистрации';
            }
        };

        return { mode, username, password, registerForm, error, handleLogin, handleRegister };
    }
};

const WorkspacePage = {
    components: { TopBar },
    template: `
        <div class="workspace-page">
            <TopBar :can-open-stats="authStore.isAdmin()" :on-open-stats="openStatsWindow" />

            <div class="flash" v-if="flash.text" :class="flash.type">{{ flash.text }}</div>
            <button v-if="channelCollapsed" class="channels-restore" @click="toggleChannels">Показать каналы</button>

            <main class="workspace-shell" :class="{ 'channels-collapsed': channelCollapsed }" :style="workspaceStyle">
                <aside class="panel channels-panel">
                    <div class="panel-header">
                        <h3>Каналы</h3>
                        <div class="panel-header-actions">
                            <button class="icon-button" @click="toggleChannels" :title="channelCollapsed ? 'Развернуть каналы' : 'Свернуть каналы'">
                                {{ channelCollapsed ? '»' : '«' }}
                            </button>
                            <button v-if="authStore.canManageCategories()" class="icon-button" @click="showCreateCategory = true" title="Новый канал">+</button>
                        </div>
                    </div>

                    <input class="search-input" v-model="categorySearch" placeholder="Поиск канала">

                    <ul class="channel-list">
                        <li
                            v-for="cat in filteredCategories"
                            :key="cat.id"
                            :class="['channel-item', { active: cat.id === selectedCategoryId }]"
                            @click="openCategory(cat.id)">
                            <div class="channel-main">
                                <span class="channel-title">{{ cat.name }}</span>
                                <span class="channel-count">{{ cat.post_count }}</span>
                            </div>
                            <div v-if="authStore.canManageCategories()" class="inline-actions" @click.stop>
                                <button class="mini-btn" @click="startEditCategory(cat)">изм.</button>
                                <button class="mini-btn danger" @click="removeCategory(cat)">x</button>
                            </div>
                        </li>
                    </ul>
                </aside>

                <div
                    v-if="canResize && !channelCollapsed"
                    class="pane-divider divider-left"
                    @mousedown="startResize('left', $event)"
                    title="Потяните для изменения ширины каналов"></div>

                <section class="panel posts-panel">
                    <div class="panel-header">
                        <div>
                            <h3>{{ currentCategoryName }}</h3>
                            <p class="panel-subtitle">Темы обсуждения в канале</p>
                        </div>
                        <button v-if="authStore.canManagePosts() && selectedCategoryId" class="primary-button" @click="showCreatePost = true">
                            Новый пост
                        </button>
                    </div>

                    <div v-if="showCreatePost" class="composer-box">
                        <input class="field-input" v-model="newPost.title" placeholder="Заголовок поста">
                        <textarea class="field-input" v-model="newPost.content" rows="4" placeholder="Текст поста"></textarea>
                        <div class="row-actions">
                            <button class="primary-button" @click="createPost">Опубликовать</button>
                            <button class="ghost-button" @click="showCreatePost = false">Отмена</button>
                        </div>
                    </div>

                    <div class="post-feed" v-if="posts.length">
                        <article
                            v-for="post in posts"
                            :key="post.id"
                            :class="['post-card', { active: post.id === selectedPostId }]"
                            @click="openPost(post.id)">
                            <div class="post-head">
                                <h4>{{ post.title }}</h4>
                                <span class="post-date">{{ shortDateTime(post.created_at) }}</span>
                            </div>
                            <p>{{ trimmed(post.content, 220) }}</p>
                            <div class="post-meta-row">
                                <span>{{ post.author }}</span>
                                <span>{{ post.comment_count }} комментариев</span>
                            </div>
                            <div class="inline-actions" v-if="authStore.canEditPost(post.author_id) || authStore.canDeletePost(post.author_id)" @click.stop>
                                <button v-if="authStore.canEditPost(post.author_id)" class="mini-btn" @click="startEditPost(post)">редактировать</button>
                                <button v-if="authStore.canDeletePost(post.author_id)" class="mini-btn danger" @click="removePost(post)">удалить</button>
                            </div>
                        </article>
                    </div>
                    <div class="empty-state" v-else>В этом канале пока нет постов</div>
                </section>

                <div
                    v-if="canResize"
                    class="pane-divider divider-right"
                    @mousedown="startResize('right', $event)"
                    title="Потяните для изменения ширины обсуждения"></div>

                <section class="panel thread-panel">
                    <div v-if="selectedPost" class="thread-wrapper">
                        <div class="panel-header">
                            <div>
                                <h3>{{ selectedPost.title }}</h3>
                                <p class="panel-subtitle">{{ selectedPost.author }} • {{ formatDate(selectedPost.created_at) }}</p>
                            </div>
                        </div>

                        <div class="thread-message">{{ selectedPost.content }}</div>

                        <div class="comments-title">Обсуждение ({{ comments.length }})</div>

                        <div class="comments-feed" v-if="comments.length">
                            <div class="comment-bubble" v-for="comment in comments" :key="comment.id">
                                <div class="comment-top">
                                    <div class="comment-author-meta">
                                        <strong>{{ comment.author }}</strong>
                                        <span class="comment-time" v-if="comment.created_at">{{ formatDate(comment.created_at) }}</span>
                                    </div>
                                    <div class="inline-actions" v-if="authStore.canEditComment(comment.author_id) || authStore.canDeleteComment(comment.author_id)">
                                        <button v-if="authStore.canEditComment(comment.author_id)" class="mini-btn" @click="startEditComment(comment)">изм.</button>
                                        <button v-if="authStore.canDeleteComment(comment.author_id)" class="mini-btn danger" @click="removeComment(comment)">удал.</button>
                                    </div>
                                </div>
                                <p>{{ comment.text }}</p>

                                <div v-if="authStore.isAdmin() && comment.sentiment" class="sentiment-result">
                                    <div class="result-title">Результат</div>
                                    <div class="result-tags">
                                        <span class="result-tag"><strong>Метка:</strong> {{ sentimentText(comment.sentiment.label) }}</span>
                                        <span class="result-tag"><strong>Уверенность:</strong> {{ percent(comment.sentiment.confidence) }}</span>
                                        <span class="result-tag"><strong>Модель:</strong> {{ comment.sentiment.model || 'n/a' }}</span>
                                        <span class="result-tag"><strong>negative:</strong> {{ percent(sentimentProbability(comment.sentiment, 'negative')) }}</span>
                                        <span class="result-tag"><strong>neutral:</strong> {{ percent(sentimentProbability(comment.sentiment, 'neutral')) }}</span>
                                        <span class="result-tag"><strong>positive:</strong> {{ percent(sentimentProbability(comment.sentiment, 'positive')) }}</span>
                                    </div>
                                </div>
                            </div>
                        </div>
                        <div class="empty-state" v-else>Комментариев пока нет</div>

                        <div class="composer-box" v-if="authStore.canComment()">
                            <textarea class="field-input" rows="3" v-model="newCommentText" placeholder="Напишите комментарий"></textarea>
                            <div class="row-actions">
                                <button class="primary-button" @click="createComment">Отправить</button>
                            </div>
                        </div>
                    </div>

                    <div v-else class="empty-state thread-empty">
                        Выберите пост слева, чтобы увидеть обсуждение.
                    </div>
                </section>
            </main>

            <div v-if="showStatsWindow" class="overlay" @click.self="showStatsWindow = false">
                <div class="dialog stats-dialog">
                    <div class="stats-header">
                        <div>
                            <h3>Статистика тем</h3>
                            <p>Распределение настроений по каждой теме обсуждения</p>
                        </div>
                        <div class="row-actions">
                            <button class="ghost-button" @click="refreshTopicAnalytics">Обновить</button>
                            <button class="ghost-button" @click="showStatsWindow = false">Закрыть</button>
                        </div>
                    </div>

                    <div v-if="topicAnalyticsLoading" class="empty-state">Загрузка статистики...</div>
                    <div v-else-if="topicAnalyticsError" class="empty-state">{{ topicAnalyticsError }}</div>
                    <div v-else-if="topicAnalytics.length === 0" class="empty-state">Пока нет тем для статистики</div>
                    <div v-else class="stats-list">
                        <article class="stats-card" v-for="topic in topicAnalytics" :key="topic.post_id">
                            <div class="stats-card-head">
                                <div>
                                    <h4>{{ topic.title }}</h4>
                                    <p>{{ topic.category_name || 'Без канала' }} • {{ shortDateTime(topic.created_at) }}</p>
                                </div>
                                <span class="stats-comments">{{ topic.total_comments }} комм.</span>
                            </div>
                            <div class="stats-tags">
                                <span class="result-tag"><strong>Доминирует:</strong> {{ sentimentText(topic.dominant_sentiment) }}</span>
                                <span class="result-tag"><strong>negative:</strong> {{ percent(topic.sentiment_distribution?.negative || 0) }}</span>
                                <span class="result-tag"><strong>neutral:</strong> {{ percent(topic.sentiment_distribution?.neutral || 0) }}</span>
                                <span class="result-tag"><strong>positive:</strong> {{ percent(topic.sentiment_distribution?.positive || 0) }}</span>
                            </div>
                        </article>
                    </div>
                </div>
            </div>

            <div v-if="showCreateCategory" class="overlay" @click.self="showCreateCategory = false">
                <div class="dialog">
                    <h3>Новый канал</h3>
                    <input class="field-input" v-model="newCategoryName" placeholder="Название канала">
                    <div class="row-actions">
                        <button class="primary-button" @click="createCategory">Создать</button>
                        <button class="ghost-button" @click="showCreateCategory = false">Отмена</button>
                    </div>
                </div>
            </div>

            <div v-if="editingCategory" class="overlay" @click.self="editingCategory = null">
                <div class="dialog">
                    <h3>Редактирование канала</h3>
                    <input class="field-input" v-model="editingCategory.name" placeholder="Название канала">
                    <div class="row-actions">
                        <button class="primary-button" @click="updateCategory">Сохранить</button>
                        <button class="ghost-button" @click="editingCategory = null">Отмена</button>
                    </div>
                </div>
            </div>

            <div v-if="editingPost" class="overlay" @click.self="editingPost = null">
                <div class="dialog">
                    <h3>Редактирование поста</h3>
                    <input class="field-input" v-model="editingPost.title" placeholder="Заголовок">
                    <textarea class="field-input" v-model="editingPost.content" rows="5" placeholder="Текст"></textarea>
                    <div class="row-actions">
                        <button class="primary-button" @click="updatePost">Сохранить</button>
                        <button class="ghost-button" @click="editingPost = null">Отмена</button>
                    </div>
                </div>
            </div>

            <div v-if="editingComment" class="overlay" @click.self="editingComment = null">
                <div class="dialog">
                    <h3>Редактирование комментария</h3>
                    <textarea class="field-input" v-model="editingComment.text" rows="4" placeholder="Комментарий"></textarea>
                    <div class="row-actions">
                        <button class="primary-button" @click="updateComment">Сохранить</button>
                        <button class="ghost-button" @click="editingComment = null">Отмена</button>
                    </div>
                </div>
            </div>
        </div>
    `,
    setup() {
        const router = useRouter();
        const route = useRoute();

        const categories = Vue.ref([]);
        const posts = Vue.ref([]);
        const selectedCategoryId = Vue.ref(null);
        const selectedPostId = Vue.ref(null);
        const selectedPost = Vue.ref(null);
        const comments = Vue.ref([]);

        const categorySearch = Vue.ref('');
        const showCreateCategory = Vue.ref(false);
        const showCreatePost = Vue.ref(false);
        const newCategoryName = Vue.ref('');
        const newPost = Vue.ref({ title: '', content: '' });
        const newCommentText = Vue.ref('');

        const editingCategory = Vue.ref(null);
        const editingPost = Vue.ref(null);
        const editingComment = Vue.ref(null);

        const flash = Vue.ref({ type: '', text: '' });
        const showStatsWindow = Vue.ref(false);
        const topicAnalytics = Vue.ref([]);
        const topicAnalyticsLoading = Vue.ref(false);
        const topicAnalyticsError = Vue.ref('');
        const channelCollapsed = Vue.ref(localStorage.getItem('layout.channels.collapsed') === '1');
        const channelWidth = Vue.ref(Number(localStorage.getItem('layout.channels.width')) || 280);
        const threadWidth = Vue.ref(Number(localStorage.getItem('layout.thread.width')) || 420);
        const viewportWidth = Vue.ref(window.innerWidth);
        const activeResize = Vue.ref(null);

        const canResize = computed(() => viewportWidth.value > 1220);
        const workspaceStyle = computed(() => ({
            '--channels-width': channelCollapsed.value ? '0px' : `${channelWidth.value}px`,
            '--thread-width': `${threadWidth.value}px`
        }));

        const filteredCategories = computed(() => {
            const q = categorySearch.value.trim().toLowerCase();
            if (!q) return categories.value;
            return categories.value.filter((item) => item.name.toLowerCase().includes(q));
        });

        const currentCategoryName = computed(() => {
            const current = categories.value.find((item) => item.id === selectedCategoryId.value);
            return current ? current.name : 'Канал';
        });

        function shortDateTime(value) {
            if (!value) return '';
            const date = new Date(value);
            return `${date.toLocaleDateString('ru-RU')} ${date.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' })}`;
        }

        function trimmed(text, max) {
            if (!text) return '';
            return text.length > max ? `${text.slice(0, max)}...` : text;
        }

        function sentimentText(label) {
            if (label === 'none' || !label) return 'нет данных';
            if (label === 'positive') return 'позитив';
            if (label === 'negative') return 'негатив';
            return 'нейтрально';
        }

        function sentimentProbability(sentiment, key) {
            const map = sentiment?.probabilities || {};
            const value = map[key] ?? sentiment?.[key];
            if (value === null || value === undefined || Number.isNaN(Number(value))) {
                return 0;
            }
            return Number(value);
        }

        function percent(value) {
            const numeric = Number(value || 0);
            const bounded = Math.max(0, Math.min(1, numeric));
            return `${(bounded * 100).toFixed(2)}%`;
        }

        function notify(type, text) {
            flash.value = { type, text };
            setTimeout(() => {
                if (flash.value.text === text) {
                    flash.value = { type: '', text: '' };
                }
            }, 2600);
        }

        function parseId(value) {
            const number = Number(value);
            return Number.isInteger(number) && number > 0 ? number : null;
        }

        function clamp(value, min, max) {
            return Math.min(max, Math.max(min, value));
        }

        function updateViewport() {
            viewportWidth.value = window.innerWidth;
        }

        function toggleChannels() {
            channelCollapsed.value = !channelCollapsed.value;
            localStorage.setItem('layout.channels.collapsed', channelCollapsed.value ? '1' : '0');
        }

        function startResize(side, event) {
            if (!canResize.value) return;
            event.preventDefault();
            activeResize.value = {
                side,
                startX: event.clientX,
                startChannelWidth: channelWidth.value,
                startThreadWidth: threadWidth.value
            };
            document.body.classList.add('is-resizing');
        }

        function onResizeMove(event) {
            if (!activeResize.value) return;
            const state = activeResize.value;
            const deltaX = event.clientX - state.startX;

            if (state.side === 'left') {
                const nextWidth = clamp(state.startChannelWidth + deltaX, 220, 460);
                channelWidth.value = nextWidth;
                localStorage.setItem('layout.channels.width', String(nextWidth));
            }

            if (state.side === 'right') {
                const nextWidth = clamp(state.startThreadWidth - deltaX, 300, 760);
                threadWidth.value = nextWidth;
                localStorage.setItem('layout.thread.width', String(nextWidth));
            }
        }

        function stopResize() {
            if (!activeResize.value) return;
            activeResize.value = null;
            document.body.classList.remove('is-resizing');
        }

        async function loadCategories() {
            categories.value = await api.getCategories();
        }

        async function loadPosts(categoryId) {
            posts.value = await api.getPosts(categoryId);
        }

        async function loadSelectedPost(postId) {
            if (!postId) {
                selectedPostId.value = null;
                selectedPost.value = null;
                comments.value = [];
                return;
            }

            const post = await api.getPost(postId);
            selectedPostId.value = post.id;
            selectedPost.value = post;
            comments.value = post.comments || [];
        }

        async function refreshTopicAnalytics() {
            if (!authStore.isAdmin()) return;
            topicAnalyticsLoading.value = true;
            topicAnalyticsError.value = '';
            try {
                const payload = await api.getTopicAnalytics();
                topicAnalytics.value = payload.topics || [];
            } catch (err) {
                topicAnalyticsError.value = err.message || 'Ошибка загрузки статистики';
            } finally {
                topicAnalyticsLoading.value = false;
            }
        }

        async function openStatsWindow() {
            showStatsWindow.value = true;
            await refreshTopicAnalytics();
        }

        async function refreshTopicAnalyticsIfVisible() {
            if (showStatsWindow.value && authStore.isAdmin()) {
                await refreshTopicAnalytics();
            }
        }

        function workspacePath(categoryId, postId = null) {
            if (!categoryId) return '/workspace';
            if (!postId) return `/workspace/${categoryId}`;
            return `/workspace/${categoryId}/${postId}`;
        }

        async function syncFromRoute() {
            if (!categories.value.length) {
                await loadCategories();
            }
            if (!categories.value.length) {
                return;
            }

            const routeCategoryId = parseId(route.params.categoryId);
            const routePostId = parseId(route.params.postId);

            const effectiveCategoryId = routeCategoryId && categories.value.some((x) => x.id === routeCategoryId)
                ? routeCategoryId
                : categories.value[0].id;

            selectedCategoryId.value = effectiveCategoryId;
            await loadPosts(effectiveCategoryId);

            let effectivePostId = routePostId && posts.value.some((x) => x.id === routePostId)
                ? routePostId
                : (posts.value[0]?.id || null);

            await loadSelectedPost(effectivePostId);

            const normalizedPath = workspacePath(effectiveCategoryId, effectivePostId);
            if (route.path !== normalizedPath) {
                await router.replace(normalizedPath);
            }
        }

        async function openCategory(categoryId) {
            await router.push(workspacePath(categoryId));
        }

        async function openPost(postId) {
            await router.push(workspacePath(selectedCategoryId.value, postId));
        }

        async function createCategory() {
            const name = newCategoryName.value.trim();
            if (!name) {
                notify('error', 'Введите название канала');
                return;
            }
            try {
                const created = await api.createCategory(name);
                showCreateCategory.value = false;
                newCategoryName.value = '';
                await loadCategories();
                await router.push(workspacePath(created.id));
                notify('success', 'Канал создан');
            } catch (err) {
                notify('error', err.message);
            }
        }

        function startEditCategory(category) {
            editingCategory.value = { id: category.id, name: category.name };
        }

        async function updateCategory() {
            if (!editingCategory.value) return;
            const payload = editingCategory.value;
            try {
                await api.updateCategory(payload.id, payload.name.trim());
                editingCategory.value = null;
                await loadCategories();
                notify('success', 'Канал обновлён');
            } catch (err) {
                notify('error', err.message);
            }
        }

        async function removeCategory(category) {
            if (!confirm(`Удалить канал "${category.name}"?`)) return;
            try {
                await api.deleteCategory(category.id);
                await loadCategories();
                const fallbackId = categories.value[0]?.id || null;
                if (fallbackId) {
                    await router.push(workspacePath(fallbackId));
                } else {
                    await router.push('/workspace');
                }
                notify('success', 'Канал удалён');
            } catch (err) {
                notify('error', err.message);
            }
        }

        async function createPost() {
            const title = newPost.value.title.trim();
            const content = newPost.value.content.trim();
            if (!title || !content || !selectedCategoryId.value) {
                notify('error', 'Заполните заголовок и текст поста');
                return;
            }
            try {
                const created = await api.createPost({
                    title,
                    content,
                    category_id: selectedCategoryId.value
                });
                newPost.value = { title: '', content: '' };
                showCreatePost.value = false;
                await loadPosts(selectedCategoryId.value);
                await router.push(workspacePath(selectedCategoryId.value, created.id));
                await refreshTopicAnalyticsIfVisible();
                notify('success', 'Пост опубликован');
            } catch (err) {
                notify('error', err.message);
            }
        }

        function startEditPost(post) {
            editingPost.value = { id: post.id, title: post.title, content: post.content };
        }

        async function updatePost() {
            if (!editingPost.value) return;
            const payload = editingPost.value;
            try {
                await api.updatePost(payload.id, {
                    title: payload.title.trim(),
                    content: payload.content.trim()
                });
                editingPost.value = null;
                await loadPosts(selectedCategoryId.value);
                await loadSelectedPost(selectedPostId.value);
                await refreshTopicAnalyticsIfVisible();
                notify('success', 'Пост обновлён');
            } catch (err) {
                notify('error', err.message);
            }
        }

        async function removePost(post) {
            if (!confirm(`Удалить пост "${post.title}"?`)) return;
            try {
                await api.deletePost(post.id);
                await loadPosts(selectedCategoryId.value);
                const fallbackPostId = posts.value[0]?.id || null;
                await router.push(workspacePath(selectedCategoryId.value, fallbackPostId));
                await refreshTopicAnalyticsIfVisible();
                notify('success', 'Пост удалён');
            } catch (err) {
                notify('error', err.message);
            }
        }

        async function createComment() {
            if (!selectedPostId.value) {
                notify('error', 'Сначала выберите пост');
                return;
            }

            const text = newCommentText.value.trim();
            if (!text) {
                notify('error', 'Комментарий пустой');
                return;
            }

            try {
                await api.createComment(selectedPostId.value, text);
                newCommentText.value = '';
                await loadSelectedPost(selectedPostId.value);
                await loadPosts(selectedCategoryId.value);
                await refreshTopicAnalyticsIfVisible();
                notify('success', 'Комментарий добавлен');
            } catch (err) {
                notify('error', `Ошибка комментария: ${err.message}`);
            }
        }

        function startEditComment(comment) {
            editingComment.value = { id: comment.id, text: comment.text };
        }

        async function updateComment() {
            if (!editingComment.value) return;
            try {
                await api.updateComment(editingComment.value.id, editingComment.value.text.trim());
                editingComment.value = null;
                await loadSelectedPost(selectedPostId.value);
                await refreshTopicAnalyticsIfVisible();
                notify('success', 'Комментарий обновлён');
            } catch (err) {
                notify('error', err.message);
            }
        }

        async function removeComment(comment) {
            if (!confirm('Удалить комментарий?')) return;
            try {
                await api.deleteComment(comment.id);
                await loadSelectedPost(selectedPostId.value);
                await loadPosts(selectedCategoryId.value);
                await refreshTopicAnalyticsIfVisible();
                notify('success', 'Комментарий удалён');
            } catch (err) {
                notify('error', err.message);
            }
        }

        const handleAuthExpired = (event) => {
            notify('error', event.detail?.message || 'Сессия истекла, выполните вход снова');
            authStore.logout();
            router.push('/login');
        };

        watch(
            () => [route.params.categoryId, route.params.postId],
            async () => {
                try {
                    await syncFromRoute();
                } catch (err) {
                    notify('error', err.message || 'Ошибка загрузки данных');
                }
            },
            { immediate: true }
        );

        onMounted(async () => {
            window.addEventListener('auth-expired', handleAuthExpired);
            window.addEventListener('resize', updateViewport);
            document.addEventListener('mousemove', onResizeMove);
            document.addEventListener('mouseup', stopResize);
            updateViewport();

            if (!route.params.categoryId) {
                try {
                    await loadCategories();
                    const firstCategoryId = categories.value[0]?.id || null;
                    if (firstCategoryId) {
                        await router.replace(workspacePath(firstCategoryId));
                    }
                } catch (err) {
                    notify('error', err.message || 'Ошибка загрузки каналов');
                }
            }
        });

        onBeforeUnmount(() => {
            window.removeEventListener('auth-expired', handleAuthExpired);
            window.removeEventListener('resize', updateViewport);
            document.removeEventListener('mousemove', onResizeMove);
            document.removeEventListener('mouseup', stopResize);
            document.body.classList.remove('is-resizing');
        });

        return {
            authStore,
            categories,
            posts,
            selectedCategoryId,
            selectedPost,
            selectedPostId,
            comments,
            categorySearch,
            showCreateCategory,
            showCreatePost,
            showStatsWindow,
            topicAnalytics,
            topicAnalyticsLoading,
            topicAnalyticsError,
            newCategoryName,
            newPost,
            newCommentText,
            editingCategory,
            editingPost,
            editingComment,
            filteredCategories,
            currentCategoryName,
            channelCollapsed,
            canResize,
            workspaceStyle,
            flash,
            openCategory,
            openPost,
            openStatsWindow,
            toggleChannels,
            startResize,
            refreshTopicAnalytics,
            createCategory,
            startEditCategory,
            updateCategory,
            removeCategory,
            createPost,
            startEditPost,
            updatePost,
            removePost,
            createComment,
            startEditComment,
            updateComment,
            removeComment,
            sentimentText,
            sentimentProbability,
            percent,
            formatDate,
            shortDateTime,
            trimmed
        };
    }
};

const App = {
    template: `<router-view />`
};

const routes = [
    { path: '/', redirect: '/workspace' },
    { path: '/login', component: LoginPage },
    { path: '/workspace/:categoryId?/:postId?', component: WorkspacePage },
    { path: '/categories', redirect: '/workspace' },
    { path: '/posts', redirect: '/workspace' },
    {
        path: '/category/:id',
        beforeEnter: (to) => ({ path: `/workspace/${to.params.id}` })
    },
    {
        path: '/post/:id/comments',
        beforeEnter: async (to) => {
            try {
                const post = await api.getPost(to.params.id);
                return { path: `/workspace/${post.category_id || ''}/${post.id}` };
            } catch (_error) {
                return { path: '/workspace' };
            }
        }
    },
    { path: '/:pathMatch(.*)*', redirect: '/workspace' }
];

const router = createRouter({
    history: createWebHashHistory(),
    routes
});

router.beforeEach((to, from, next) => {
    const isAuthenticated = authStore.isAuthenticated;
    if (to.path !== '/login' && !isAuthenticated) {
        next('/login');
        return;
    }
    if (to.path === '/login' && isAuthenticated) {
        next('/workspace');
        return;
    }
    next();
});

const app = createApp(App);
app.use(router);
app.mount('#app');
