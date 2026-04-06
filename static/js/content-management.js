document.addEventListener('DOMContentLoaded', function() {
    // Инициализация управления категориями
    initializeCategoryManagement();
    // Инициализация управления постами
    initializePostManagement();
    // Инициализация управления комментариями
    initializeCommentManagement();
});

function initializeCategoryManagement() {
    const categoryActions = document.getElementById('categoryActions');
    if (categoryActions && canManageCategories()) {
        const createButton = document.createElement('button');
        createButton.className = 'primary-button';
        createButton.textContent = 'Создать категорию';
        createButton.onclick = () => document.getElementById('createCategoryForm').style.display = 'block';
        categoryActions.appendChild(createButton);
    }

    // Обработчик формы создания категории
    const newCategoryForm = document.getElementById('newCategoryForm');
    if (newCategoryForm) {
        newCategoryForm.onsubmit = async (e) => {
            e.preventDefault();
            const formData = new FormData(newCategoryForm);
            try {
                const response = await fetchAuth('/api/categories', {
                    method: 'POST',
                    body: JSON.stringify(Object.fromEntries(formData))
                });
                if (response.ok) {
                    window.location.reload();
                } else {
                    alert('Ошибка при создании категории');
                }
            } catch (error) {
                console.error('Error:', error);
            }
        };
    }

    // Добавление кнопок управления для каждой категории
    document.querySelectorAll('.category-item-actions').forEach(actions => {
        const categoryId = actions.closest('li').dataset.categoryId;
        if (canManageCategories()) {
            const deleteButton = document.createElement('button');
            deleteButton.className = 'danger-button action-button';
            deleteButton.textContent = 'Удалить';
            deleteButton.onclick = () => deleteCategory(categoryId);
            actions.appendChild(deleteButton);
        }
    });
}

function initializePostManagement() {
    const categoryActions = document.querySelector('.category-actions');
    if (categoryActions && canManagePosts()) {
        const createButton = document.createElement('button');
        createButton.className = 'primary-button';
        createButton.textContent = 'Создать пост';
        createButton.onclick = () => document.getElementById('createPostForm').style.display = 'block';
        categoryActions.appendChild(createButton);
    }

    // Обработчик формы создания поста
    const newPostForm = document.getElementById('newPostForm');
    if (newPostForm) {
        newPostForm.onsubmit = async (e) => {
            e.preventDefault();
            const categoryId = document.querySelector('.category-actions').dataset.categoryId;
            const formData = new FormData(newPostForm);
            const data = Object.fromEntries(formData);
            data.category_id = categoryId;

            try {
                const response = await fetchAuth('/api/posts', {
                    method: 'POST',
                    body: JSON.stringify(data)
                });
                if (response.ok) {
                    window.location.reload();
                } else {
                    alert('Ошибка при создании поста');
                }
            } catch (error) {
                console.error('Error:', error);
            }
        };
    }

    // Добавление кнопок управления для каждого поста
    document.querySelectorAll('.post-card').forEach(post => {
        const actions = post.querySelector('.post-actions');
        const postId = post.dataset.postId;
        const authorId = post.dataset.authorId;

        if (canEditPost(authorId)) {
            const editButton = document.createElement('button');
            editButton.className = 'edit-button action-button';
            editButton.textContent = 'Редактировать';
            editButton.onclick = () => showEditPostForm(postId);
            actions.appendChild(editButton);

            const deleteButton = document.createElement('button');
            deleteButton.className = 'delete-button action-button';
            deleteButton.textContent = 'Удалить';
            deleteButton.onclick = () => deletePost(postId);
            actions.appendChild(deleteButton);
        }
    });
}

function initializeCommentManagement() {
    // Показываем форму комментария только авторизованным пользователям
    const commentForm = document.getElementById('createCommentForm');
    if (commentForm) {
        commentForm.style.display = canComment() ? 'block' : 'none';
    }

    // Обработчик формы создания комментария
    const newCommentForm = document.getElementById('newCommentForm');
    if (newCommentForm) {
        newCommentForm.onsubmit = async (e) => {
            e.preventDefault();
            const postId = window.location.pathname.split('/').pop();
            const formData = new FormData(newCommentForm);
            
            try {
                const response = await fetchAuth(`/api/posts/${postId}/comments`, {
                    method: 'POST',
                    body: JSON.stringify(Object.fromEntries(formData))
                });
                if (response.ok) {
                    window.location.reload();
                } else {
                    alert('Ошибка при создании комментария');
                }
            } catch (error) {
                console.error('Error:', error);
            }
        };
    }

    // Добавление кнопок управления для каждого комментария
    document.querySelectorAll('.comment-card').forEach(comment => {
        const actions = comment.querySelector('.comment-actions');
        const commentId = comment.dataset.commentId;
        const authorId = comment.dataset.authorId;

        if (canEditPost(authorId)) { // Используем ту же логику, что и для постов
            const editButton = document.createElement('button');
            editButton.className = 'edit-button action-button';
            editButton.textContent = 'Редактировать';
            editButton.onclick = () => showEditCommentForm(commentId);
            actions.appendChild(editButton);

            const deleteButton = document.createElement('button');
            deleteButton.className = 'delete-button action-button';
            deleteButton.textContent = 'Удалить';
            deleteButton.onclick = () => deleteComment(commentId);
            actions.appendChild(deleteButton);
        }
    });
}

// Вспомогательные функции для управления контентом
async function deleteCategory(categoryId) {
    if (!confirm('Вы уверены, что хотите удалить эту категорию?')) return;
    
    try {
        const response = await fetchAuth(`/api/categories/${categoryId}`, {
            method: 'DELETE'
        });
        if (response.ok) {
            window.location.reload();
        } else {
            alert('Ошибка при удалении категории');
        }
    } catch (error) {
        console.error('Error:', error);
    }
}

async function showEditPostForm(postId) {
    const dialog = document.getElementById('editPostDialog');
    const form = document.getElementById('editPostForm');
    const titleInput = document.getElementById('editPostTitle');
    const contentInput = document.getElementById('editPostContent');
    const postCard = document.querySelector(`[data-post-id="${postId}"]`);
    
    titleInput.value = postCard.querySelector('h2').textContent;
    contentInput.value = postCard.querySelector('p').textContent;
    document.getElementById('editPostId').value = postId;
    
    dialog.style.display = 'flex';
}

async function deletePost(postId) {
    if (!confirm('Вы уверены, что хотите удалить этот пост?')) return;
    
    try {
        const response = await fetchAuth(`/api/posts/${postId}`, {
            method: 'DELETE'
        });
        if (response.ok) {
            window.location.reload();
        } else {
            alert('Ошибка при удалении поста');
        }
    } catch (error) {
        console.error('Error:', error);
    }
}

async function showEditCommentForm(commentId) {
    const dialog = document.getElementById('editCommentDialog');
    const textInput = document.getElementById('editCommentText');
    const commentCard = document.querySelector(`[data-comment-id="${commentId}"]`);
    
    textInput.value = commentCard.querySelector('p').textContent;
    document.getElementById('editCommentId').value = commentId;
    
    dialog.style.display = 'flex';
}

async function deleteComment(commentId) {
    if (!confirm('Вы уверены, что хотите удалить этот комментарий?')) return;
    
    try {
        const response = await fetchAuth(`/api/comments/${commentId}`, {
            method: 'DELETE'
        });
        if (response.ok) {
            window.location.reload();
        } else {
            alert('Ошибка при удалении комментария');
        }
    } catch (error) {
        console.error('Error:', error);
    }
}

// Обработчики сохранения изменений
const editPostForm = document.getElementById('editPostForm');
if (editPostForm) {
    editPostForm.onsubmit = async (e) => {
        e.preventDefault();
        const postId = document.getElementById('editPostId').value;
        const title = document.getElementById('editPostTitle').value.trim();
        const content = document.getElementById('editPostContent').value.trim();
        if (!title || !content) {
            alert('Заголовок и содержание обязательны');
            return;
        }

        try {
            const resp = await fetchAuth(`/api/posts/${postId}`, {
                method: 'PUT',
                body: JSON.stringify({ title, content })
            });
            if (resp.ok) {
                window.location.reload();
            } else {
                const data = await resp.json();
                alert(data.error || 'Ошибка при сохранении поста');
            }
        } catch (err) {
            console.error(err);
            alert('Ошибка при сохранении поста');
        }
    };
}

const editCommentForm = document.getElementById('editCommentForm');
if (editCommentForm) {
    editCommentForm.onsubmit = async (e) => {
        e.preventDefault();
        const commentId = document.getElementById('editCommentId').value;
        const text = document.getElementById('editCommentText').value.trim();
        if (!text) {
            alert('Комментарий не может быть пустым');
            return;
        }

        try {
            const resp = await fetchAuth(`/api/comments/${commentId}`, {
                method: 'PUT',
                body: JSON.stringify({ text })
            });
            if (resp.ok) {
                window.location.reload();
            } else {
                const data = await resp.json();
                alert(data.error || 'Ошибка при сохранении комментария');
            }
        } catch (err) {
            console.error(err);
            alert('Ошибка при сохранении комментария');
        }
    };
}