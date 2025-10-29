from flask import Flask, render_template, request, jsonify
from models import db, Category, Post, Comment, User, Role
from datetime import datetime
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity, get_jwt
from werkzeug.security import generate_password_hash
import os

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///blog.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_VERIFY_SUB'] = False
app.config['JWT_SECRET_KEY'] = 'secret-key-2025'
app.config['JWT_ALGORITHM'] = 'HS256'
db.init_app(app)
jwt = JWTManager(app)

# =======================
# Вспомогательные функции
# =======================

def role_required(*allowed_roles):
    def wrapper(fn):
        def decorator(*args, **kwargs):
            current_user_id = get_jwt_identity()
            user = User.query.get(current_user_id)
            if not user or user.role.name not in allowed_roles:
                return jsonify({'error': 'Недостаточно прав'}), 403
            return fn(*args, **kwargs)
        decorator.__name__ = fn.__name__
        return decorator
    return wrapper

def create_initial_data():
    if Role.query.count() == 0:
        roles = [
            Role(name='admin'),
            Role(name='writer'),
            Role(name='commenter')
        ]
        db.session.add_all(roles)
        db.session.commit()
        print(" Созданы роли: admin, writer, commenter")

    if User.query.count() == 0:
        # Получаем роли
        admin_role = Role.query.filter_by(name='admin').first()
        writer_role = Role.query.filter_by(name='writer').first()
        commenter_role = Role.query.filter_by(name='commenter').first()

        # Админ
        admin = User(username='admin', email='admin@example.com')
        admin.set_password('admin')
        admin.role = admin_role

        # Писатель
        writer = User(username='writer1', email='writer1@example.com')
        writer.set_password('123')
        writer.role = writer_role

        # Комментатор
        commenter = User(username='user1', email='user1@example.com')
        commenter.set_password('123')
        commenter.role = commenter_role

        db.session.add_all([admin, writer, commenter])
        db.session.commit()
        print(" Созданы тестовые пользователи:")

# =======================
# Аутентификация
# =======================

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'error': 'Требуется логин и пароль'}), 400

    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        return jsonify({'error': 'Неверные данные'}), 401

    access_token = create_access_token(identity=user.id)
    return jsonify({
        'access_token': access_token,
        'user': {
            'id': user.id,
            'username': user.username,
            'role': user.role.name
        }
    }), 200

# =======================
# Пользователи (только для админа)
# =======================

@app.route('/api/users', methods=['GET'])
@jwt_required()
def get_users():
    current_user_id = get_jwt_identity()
    current_user = User.query.get(current_user_id)
    if current_user.role.name != 'admin':
        return jsonify({'error': 'Только админ может просматривать пользователей'}), 403

    users = User.query.all()
    return jsonify([{
        'id': u.id,
        'username': u.username,
        'email': u.email,
        'role': u.role.name
    } for u in users]), 200

@app.route('/api/users/<int:user_id>/role', methods=['PUT'])
@jwt_required()
def change_user_role(user_id):
    current_user_id = get_jwt_identity()
    current_user = User.query.get(current_user_id)
    if current_user.role.name != 'admin':
        return jsonify({'error': 'Только админ может менять роли'}), 403

    user = User.query.get_or_404(user_id)
    data = request.get_json()
    role_name = data.get('role')

    if role_name not in ['admin', 'writer', 'commenter']:
        return jsonify({'error': 'Недопустимая роль'}), 400

    role = Role.query.filter_by(name=role_name).first()
    if not role:
        return jsonify({'error': 'Роль не найдена'}), 404

    user.role = role
    db.session.commit()
    return jsonify({'message': f'Роль пользователя {user.username} изменена на {role_name}'}), 200

# =======================
# ВЕБ-МАРШРУТЫ (без авторизации — только чтение)
# =======================

@app.route('/')
def index():
    return "Главная страница. Используйте API или веб-интерфейс."

@app.route('/posts')
def all_posts():
    posts = Post.query.all()
    return render_template('posts.html', posts=posts)

@app.route('/post/<int:post_id>')
def show_post(post_id):
    post = Post.query.get_or_404(post_id)
    return render_template('post.html', post=post)

@app.route('/post/<int:post_id>/comments')
def show_comments(post_id):
    post = Post.query.get_or_404(post_id)
    return render_template('comments.html', post=post)

@app.route('/categories')
def all_categories():
    categories = Category.query.all()
    for category in categories:
        category.post_count = len(category.posts)
    return render_template('categories.html', categories=categories)

@app.route('/category/<int:category_id>')
def category_posts(category_id):
    category = Category.query.get_or_404(category_id)
    posts = Post.query.filter_by(category_id=category_id).all()
    return render_template('category.html', category=category, posts=posts)

# =======================
# REST API (JSON)
# =======================

# GET /api/categories — получить все категории (публично)
@app.route('/api/categories', methods=['GET'])
def get_categories():
    categories = Category.query.all()
    return jsonify([
        {
            'id': c.id,
            'name': c.name,
            'post_count': len(c.posts)
        }
        for c in categories
    ]), 200

# POST /api/categories — создать категорию (только writer+)
@app.route('/api/categories', methods=['POST'])
@jwt_required()
def create_category():
    current_user_id = get_jwt_identity()
    current_user = User.query.get(current_user_id)
    if current_user.role.name not in ['writer', 'admin']:
        return jsonify({'error': 'Только писатели и админы могут создавать категории'}), 403

    data = request.get_json()
    if not data:
        return jsonify({'error': 'JSON data required'}), 400

    name = data.get('name', '').strip()
    if not name:
        return jsonify({'error': 'Category name is required'}), 400
    if len(name) > 100:
        return jsonify({'error': 'Category name too long (max 100 chars)'}), 400
    if Category.query.filter_by(name=name).first():
        return jsonify({'error': 'Category with this name already exists'}), 409

    new_category = Category(name=name)
    db.session.add(new_category)
    db.session.commit()

    return jsonify({'id': new_category.id, 'name': new_category.name}), 201

# GET /api/posts — получить все посты (публично)
@app.route('/api/posts', methods=['GET'])
def get_posts():
    posts = Post.query.all()
    return jsonify([
        {
            'id': p.id,
            'title': p.title,
            'content': p.content,
            'created_at': p.created_at.isoformat() if p.created_at else None,
            'category_id': p.category_id,
            'category_name': p.category.name if p.category else None,
            'author': p.author.username,
            'comment_count': len(p.comments)
        }
        for p in posts
    ]), 200

# POST /api/posts — создать пост (только writer+)
@app.route('/api/posts', methods=['POST'])
@jwt_required()
def create_post():
    current_user_id = get_jwt_identity()
    current_user = User.query.get(current_user_id)
    if current_user.role.name not in ['writer', 'admin']:
        return jsonify({'error': 'Только писатели и админы могут создавать посты'}), 403

    data = request.get_json()
    if not data:
        return jsonify({'error': 'JSON data required'}), 400

    title = data.get('title', '').strip()
    content = data.get('content', '').strip()
    category_id = data.get('category_id')
    created_at_str = data.get('created_at')

    if not title:
        return jsonify({'error': 'Post title is required'}), 400
    if not content:
        return jsonify({'error': 'Post content is required'}), 400
    if Post.query.filter_by(title=title).first():
        return jsonify({'error': 'Post with this title already exists'}), 409

    if created_at_str:
        if not Post.is_valid_date(created_at_str):
            return jsonify({'error': 'Invalid date format. Use YYYY-MM-DD'}), 400
        created_at = datetime.strptime(created_at_str, '%Y-%m-%d')
    else:
        created_at = datetime.utcnow()

    if category_id is not None:
        category = Category.query.get(category_id)
        if not category:
            return jsonify({'error': f'Category with id {category_id} not found'}), 404
    else:
        category = None

    new_post = Post(
        title=title,
        content=content,
        created_at=created_at,
        category=category,
        author_id=current_user_id
    )

    db.session.add(new_post)
    db.session.commit()

    return jsonify({
        'id': new_post.id,
        'title': new_post.title,
        'content': new_post.content,
        'created_at': new_post.created_at.isoformat(),
        'category_id': new_post.category_id,
        'category_name': new_post.category.name if new_post.category else None,
        'author_id': new_post.author_id
    }), 201

# GET /api/posts?category_id=1 — посты по категории (публично)
@app.route('/api/posts', methods=['GET'])
def get_posts_by_category():
    category_id = request.args.get('category_id', type=int)
    if not category_id:
        return get_posts()

    category = Category.query.get(category_id)
    if not category:
        return jsonify({'error': 'Category not found'}), 404

    posts = Post.query.filter_by(category_id=category_id).all()
    return jsonify([
        {
            'id': p.id,
            'title': p.title,
            'content': p.content,
            'created_at': p.created_at.isoformat(),
            'category_id': p.category_id,
            'author': p.author.username,
            'comment_count': len(p.comments)
        }
        for p in posts
    ]), 200

# GET /api/categories/<id> — одна категория (публично)
@app.route('/api/categories/<int:category_id>', methods=['GET'])
def get_category(category_id):
    category = Category.query.get_or_404(category_id)
    return jsonify({
        'id': category.id,
        'name': category.name,
        'post_count': len(category.posts)
    }), 200

# DELETE /api/categories/<id> (только admin)
@app.route('/api/categories/<int:category_id>', methods=['DELETE'])
@jwt_required()
def delete_category(category_id):
    current_user_id = get_jwt_identity()
    current_user = User.query.get(current_user_id)
    if current_user.role.name != 'admin':
        return jsonify({'error': 'Только админ может удалять категории'}), 403

    category = Category.query.get_or_404(category_id)
    Post.query.filter_by(category_id=category_id).delete()
    db.session.delete(category)
    db.session.commit()
    return jsonify({'message': f'Category {category.name} deleted'}), 200

# DELETE /api/posts/<id> (только admin или автор)
@app.route('/api/posts/<int:post_id>', methods=['DELETE'])
@jwt_required()
def delete_post(post_id):
    current_user_id = get_jwt_identity()
    current_user = User.query.get(current_user_id)
    post = Post.query.get_or_404(post_id)

    # Админ или автор может удалить
    if current_user.role.name != 'admin' and post.author_id != current_user_id:
        return jsonify({'error': 'Вы можете удалить только свои посты'}), 403

    db.session.delete(post)
    db.session.commit()
    return jsonify({'message': f'Post "{post.title}" deleted'}), 200

# PUT /api/posts/<id> — обновить пост (только admin или автор)
@app.route('/api/posts/<int:post_id>', methods=['PUT'])
@jwt_required()
def update_post(post_id):
    current_user_id = get_jwt_identity()
    current_user = User.query.get(current_user_id)
    post = Post.query.get_or_404(post_id)

    if current_user.role.name != 'admin' and post.author_id != current_user_id:
        return jsonify({'error': 'Вы можете редактировать только свои посты'}), 403

    data = request.get_json()
    if not data:
        return jsonify({'error': 'JSON data required'}), 400

    title = data.get('title', '').strip()
    content = data.get('content', '').strip()
    category_id = data.get('category_id')
    created_at_str = data.get('created_at')

    if title:
        existing = Post.query.filter(Post.title == title, Post.id != post_id).first()
        if existing:
            return jsonify({'error': 'Post with this title already exists'}), 409
        post.title = title

    if content:
        post.content = content

    if created_at_str:
        if not Post.is_valid_date(created_at_str):
            return jsonify({'error': 'Invalid date format. Use YYYY-MM-DD'}), 400
        post.created_at = datetime.strptime(created_at_str, '%Y-%m-%d')

    if category_id is not None:
        if category_id == 0:
            post.category_id = None
        else:
            category = Category.query.get(category_id)
            if not category:
                return jsonify({'error': f'Category with id {category_id} not found'}), 404
            post.category_id = category_id

    db.session.commit()
    return jsonify({
        'id': post.id,
        'title': post.title,
        'content': post.content,
        'created_at': post.created_at.isoformat(),
        'category_id': post.category_id,
        'author_id': post.author_id
    }), 200

# =======================
# Комментарии (только для авторизованных commenter+)
# =======================

@app.route('/api/posts/<int:post_id>/comments', methods=['POST'])
@jwt_required()
def create_comment(post_id):
    current_user_id = get_jwt_identity()
    current_user = User.query.get(current_user_id)
    if current_user.role.name not in ['commenter', 'writer', 'admin']:
        return jsonify({'error': 'Только зарегистрированные пользователи могут комментировать'}), 403

    post = Post.query.get_or_404(post_id)
    data = request.get_json()
    text = data.get('text', '').strip()

    if not text:
        return jsonify({'error': 'Комментарий не может быть пустым'}), 400

    comment = Comment(
        text=text,
        post_id=post_id,
        author_id=current_user_id
    )
    db.session.add(comment)
    db.session.commit()

    return jsonify({
        'id': comment.id,
        'text': comment.text,
        'author_id': comment.author_id,
        'post_id': comment.post_id
    }), 201

# =======================
# Запуск
# =======================

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        create_initial_data()

        if Category.query.count() == 0:
            categories = ['Книги', 'Телефоны', 'Обувь', 'Программирование']
            for name in categories:
                cat = Category(name=name)
                db.session.add(cat)
            db.session.commit()

        if Post.query.count() == 0:
            print('222')
            books = Category.query.filter_by(name='Книги').first()
            phones = Category.query.filter_by(name='Телефоны').first()
            programming = Category.query.filter_by(name='Программирование').first()
            shoes = Category.query.filter_by(name='Обувь').first()
            admin = User.query.filter_by(username='admin').first()
            if books and phones and programming and shoes and admin:
                post1 = Post(
                    title="Методички или литература?",
                    content="Берите все",
                    category=books,
                    author=admin,
                    created_at=datetime(2025, 6, 19)
                )
                post2 = Post(
                    title="Как приклеить стекло",
                    content="Доверьтесь профессионалам или купите набор для наклейки",
                    category=phones,
                    author=admin,
                    created_at=datetime(2025, 3, 4)
                )
                post3 = Post(
                    title="Советы по программированию",
                    content="Начните с Python, изучите основы алгоритмов и структур данных.",
                    category=programming,
                    author=admin,
                    created_at=datetime(2025, 7, 10)
                )
                post4 = Post(
                    title="Лучшие модели обуви",
                    content="Обзор популярных брендов и советы по выбору.",
                    category=shoes,
                    author=admin,
                    created_at=datetime(2025, 8, 15)
                )
                db.session.add_all([post1, post2, post3, post4])
                db.session.commit()

    app.run(debug=True)