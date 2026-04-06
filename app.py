from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import wraps
import json
import math
import time
from threading import Lock
import os
import re
from urllib import error as urllib_error
from urllib import request as urllib_request

from flask import Flask, Response, g, jsonify, render_template, request
from flask_jwt_extended import JWTManager, create_access_token, get_jwt_identity, jwt_required
from sqlalchemy import inspect, text

from models import Category, Comment, Post, Role, User, db

try:
    from prometheus_client import (
        CONTENT_TYPE_LATEST,
        CollectorRegistry,
        Counter as PromCounter,
        Gauge,
        Histogram,
        generate_latest,
    )
except Exception:  # pragma: no cover - optional dependency
    CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"
    CollectorRegistry = None
    PromCounter = None
    Gauge = None
    Histogram = None
    generate_latest = None


app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///blog.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["JWT_VERIFY_SUB"] = False
app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY", "secret-key-2025")
app.config["JWT_ALGORITHM"] = "HS256"
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(days=14)
app.config["SERVICE_VERSION"] = os.getenv("SERVICE_VERSION", "1.0.0")

db.init_app(app)
jwt = JWTManager(app)

started_at = datetime.now(timezone.utc)
stats_lock = Lock()
request_counter = Counter()
status_counter = Counter()
bootstrap_lock = Lock()
bootstrap_done = False

sentiment_service_url = os.getenv("SENTIMENT_SERVICE_URL", "http://127.0.0.1:5001/analyze")
sentiment_service_info_url = os.getenv("SENTIMENT_SERVICE_INFO_URL", "http://127.0.0.1:5001/info")
telemetry_enabled = False

if PromCounter and Histogram and Gauge and CollectorRegistry:
    metrics_registry = CollectorRegistry(auto_describe=True)
    http_requests_total_metric = PromCounter(
        "topicflow_http_requests_total",
        "Total HTTP requests in topicflow-app.",
        ("method", "endpoint", "status"),
        registry=metrics_registry,
    )
    http_request_duration_metric = Histogram(
        "topicflow_http_request_duration_seconds",
        "HTTP request duration in topicflow-app.",
        ("method", "endpoint"),
        registry=metrics_registry,
    )
    app_uptime_metric = Gauge(
        "topicflow_uptime_seconds",
        "Uptime of topicflow-app in seconds.",
        registry=metrics_registry,
    )
    app_info_metric = Gauge(
        "topicflow_app_info",
        "Application info labels.",
        ("service", "version"),
        registry=metrics_registry,
    )
    app_info_metric.labels("topicflow-app", app.config["SERVICE_VERSION"]).set(1)
else:
    metrics_registry = None
    http_requests_total_metric = None
    http_request_duration_metric = None
    app_uptime_metric = None
    app_info_metric = None


def configure_telemetry(flask_app):
    global telemetry_enabled
    otel_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not otel_endpoint:
        telemetry_enabled = False
        return

    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.flask import FlaskInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except Exception:
        telemetry_enabled = False
        return

    service_name = os.getenv("OTEL_SERVICE_NAME", "topicflow-app")
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    processor = BatchSpanProcessor(OTLPSpanExporter(endpoint=otel_endpoint))
    provider.add_span_processor(processor)
    trace.set_tracer_provider(provider)
    FlaskInstrumentor().instrument_app(flask_app)
    telemetry_enabled = True


configure_telemetry(app)


def api_error(message, code):
    return jsonify({"error": message}), code


def normalize_role_name(role_name):
    if role_name == "commenter":
        return "user"
    return role_name


def get_user_role_name(user):
    if not user or not user.role:
        return None
    return normalize_role_name(user.role.name)


def user_has_role(user, *roles):
    return get_user_role_name(user) in roles


def get_current_user(optional=False):
    try:
        user_id = get_jwt_identity()
    except Exception:
        if optional:
            return None
        raise

    if not user_id:
        return None
    return User.query.get(user_id)


def role_required(*allowed_roles):
    def wrapper(fn):
        @wraps(fn)
        def decorator(*args, **kwargs):
            current_user = get_current_user(optional=False)
            if not current_user or not user_has_role(current_user, *allowed_roles):
                return jsonify({"error": "Insufficient permissions"}), 403
            return fn(*args, **kwargs)

        return decorator

    return wrapper


def serialize_comment(comment, include_sentiment=False):
    payload = {
        "id": comment.id,
        "text": comment.text,
        "created_at": comment.created_at.isoformat() if comment.created_at else None,
        "author_id": comment.author_id,
        "author": comment.author.username if comment.author else "unknown",
    }
    if include_sentiment:
        source = comment.sentiment_source or "manual_input"
        negative = comment.sentiment_negative if comment.sentiment_negative is not None else 0.0
        neutral = comment.sentiment_neutral if comment.sentiment_neutral is not None else 0.0
        positive = comment.sentiment_positive if comment.sentiment_positive is not None else 0.0
        confidence = comment.sentiment_score if comment.sentiment_score is not None else 0.0
        payload["sentiment"] = {
            "source": source,
            "label": comment.sentiment_label,
            "score": confidence,
            "confidence": confidence,
            "model": comment.sentiment_model,
            "negative": negative,
            "neutral": neutral,
            "positive": positive,
            "probabilities": {
                "negative": negative,
                "neutral": neutral,
                "positive": positive,
            },
            "updated_at": comment.sentiment_updated_at.isoformat() if comment.sentiment_updated_at else None,
        }
    return payload


def fallback_sentiment_analyze(text_value):
    text_value = " ".join((text_value or "").split())
    if not text_value:
        return {
            "source": "manual_input",
            "label": "neutral",
            "score": 1.0,
            "model": "empty-input",
            "probabilities": {"negative": 0.0, "neutral": 1.0, "positive": 0.0},
            "engine": "fallback",
        }

    positive_words = {"good", "great", "excellent", "love", "like", "awesome", "cool", "best", "super", "nice"}
    negative_words = {"bad", "awful", "terrible", "hate", "worst", "poor", "boring", "annoying", "fail"}
    tokens = [token.strip(".,!?;:()[]{}\"'").lower() for token in text_value.split()]
    pos = sum(1 for token in tokens if token in positive_words)
    neg = sum(1 for token in tokens if token in negative_words)
    delta = pos - neg

    if delta > 0:
        label = "positive"
    elif delta < 0:
        label = "negative"
    else:
        label = "neutral"

    confidence = 0.55 + min(0.44, abs(delta) / max(len(tokens), 1))
    confidence = float(max(0.0, min(1.0, confidence)))
    confidence = round(math.sqrt(confidence), 4)

    if label == "positive":
        probabilities = {
            "negative": round((1.0 - confidence) * 0.35, 4),
            "neutral": round((1.0 - confidence) * 0.65, 4),
            "positive": confidence,
        }
    elif label == "negative":
        probabilities = {
            "negative": confidence,
            "neutral": round((1.0 - confidence) * 0.65, 4),
            "positive": round((1.0 - confidence) * 0.35, 4),
        }
    else:
        neutral_value = max(0.55, confidence)
        side = round((1.0 - neutral_value) / 2.0, 4)
        probabilities = {"negative": side, "neutral": round(neutral_value, 4), "positive": side}

    return {
        "source": "manual_input",
        "label": label,
        "score": round(probabilities[label], 4),
        "model": "lexical-fallback",
        "probabilities": probabilities,
        "engine": "fallback",
    }


def get_sentiment_service_info():
    request_payload = urllib_request.Request(sentiment_service_info_url, method="GET")
    try:
        with urllib_request.urlopen(request_payload, timeout=6) as response:
            raw = response.read().decode("utf-8")
        payload = json.loads(raw)
        payload["service_url"] = sentiment_service_info_url
        payload["service_reachable"] = True
        return payload
    except Exception as exc:
        return {
            "service_url": sentiment_service_info_url,
            "service_reachable": False,
            "error": str(exc),
        }


def analyze_with_sentiment_service(text_value):
    body = json.dumps({"text": text_value}).encode("utf-8")
    request_payload = urllib_request.Request(
        sentiment_service_url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib_request.urlopen(request_payload, timeout=10) as response:
            raw = response.read().decode("utf-8")
        payload = json.loads(raw)
        if "analysis" in payload and isinstance(payload["analysis"], dict):
            analysis = payload["analysis"]
        else:
            analysis = payload
        analysis["service_url"] = sentiment_service_url
        analysis["service_reachable"] = True
        return analysis
    except (urllib_error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        fallback = fallback_sentiment_analyze(text_value)
        fallback["model"] = "service-unavailable-fallback"
        fallback["service_error"] = str(exc)
        fallback["service_url"] = sentiment_service_url
        fallback["service_reachable"] = False
        return fallback


def analyze_comment_sentiment(comment):
    analysis = analyze_with_sentiment_service(comment.text)
    probabilities = analysis.get("probabilities", {})
    comment.sentiment_source = analysis.get("source", "manual_input")
    comment.sentiment_label = analysis["label"]
    comment.sentiment_score = analysis["score"]
    comment.sentiment_model = analysis["model"]
    comment.sentiment_negative = probabilities.get("negative")
    comment.sentiment_neutral = probabilities.get("neutral")
    comment.sentiment_positive = probabilities.get("positive")
    comment.sentiment_updated_at = datetime.utcnow()


def ensure_comment_sentiment_columns():
    inspector = inspect(db.engine)
    table_names = inspector.get_table_names()
    if "comment" not in table_names:
        return

    columns = {column["name"] for column in inspector.get_columns("comment")}
    statements = []
    if "sentiment_label" not in columns:
        statements.append("ALTER TABLE comment ADD COLUMN sentiment_label VARCHAR(20)")
    if "created_at" not in columns:
        statements.append("ALTER TABLE comment ADD COLUMN created_at DATETIME")
    if "sentiment_score" not in columns:
        statements.append("ALTER TABLE comment ADD COLUMN sentiment_score FLOAT")
    if "sentiment_model" not in columns:
        statements.append("ALTER TABLE comment ADD COLUMN sentiment_model VARCHAR(120)")
    if "sentiment_source" not in columns:
        statements.append("ALTER TABLE comment ADD COLUMN sentiment_source VARCHAR(60)")
    if "sentiment_negative" not in columns:
        statements.append("ALTER TABLE comment ADD COLUMN sentiment_negative FLOAT")
    if "sentiment_neutral" not in columns:
        statements.append("ALTER TABLE comment ADD COLUMN sentiment_neutral FLOAT")
    if "sentiment_positive" not in columns:
        statements.append("ALTER TABLE comment ADD COLUMN sentiment_positive FLOAT")
    if "sentiment_updated_at" not in columns:
        statements.append("ALTER TABLE comment ADD COLUMN sentiment_updated_at DATETIME")

    if not statements:
        return

    with db.engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def ensure_roles():
    roles_by_name = {role.name: role for role in Role.query.all()}

    for role_name in ("admin", "writer", "user"):
        if role_name not in roles_by_name:
            role = Role(name=role_name)
            db.session.add(role)
            roles_by_name[role_name] = role

    db.session.flush()

    legacy_role = roles_by_name.get("commenter")
    user_role = roles_by_name.get("user")
    if legacy_role and user_role:
        for legacy_user in list(legacy_role.users):
            legacy_user.role = user_role
        db.session.delete(legacy_role)

    db.session.commit()


def create_initial_users():
    admin_role = Role.query.filter_by(name="admin").first()
    writer_role = Role.query.filter_by(name="writer").first()
    user_role = Role.query.filter_by(name="user").first()

    if not User.query.filter_by(username="admin").first():
        admin = User(username="admin", email="admin@example.com")
        admin.set_password("admin")
        admin.role = admin_role
        db.session.add(admin)

    if not User.query.filter_by(username="writer1").first():
        writer = User(username="writer1", email="writer1@example.com")
        writer.set_password("123")
        writer.role = writer_role
        db.session.add(writer)

    if not User.query.filter_by(username="user1").first():
        user = User(username="user1", email="user1@example.com")
        user.set_password("123")
        user.role = user_role
        db.session.add(user)

    db.session.commit()


def seed_discussion_data():
    categories = [
        "Web Development",
        "Artificial Intelligence",
        "Mobile Apps",
        "Databases",
    ]
    for name in categories:
        if not Category.query.filter_by(name=name).first():
            db.session.add(Category(name=name))
    db.session.commit()

    if Post.query.count() > 0:
        return

    admin = User.query.filter_by(username="admin").first()
    writer = User.query.filter_by(username="writer1").first()
    ai = Category.query.filter_by(name="Artificial Intelligence").first()
    web = Category.query.filter_by(name="Web Development").first()
    dbs = Category.query.filter_by(name="Databases").first()

    if not all([admin, writer, ai, web, dbs]):
        return

    posts = [
        Post(
            title="Should teams use AI for code reviews?",
            content="Share practical examples where AI review helped or harmed release quality.",
            category=ai,
            author=admin,
            created_at=datetime(2026, 2, 10),
        ),
        Post(
            title="Favorite stack for modern web apps",
            content="What combination of frontend and backend gives you the best developer speed?",
            category=web,
            author=writer,
            created_at=datetime(2026, 2, 18),
        ),
        Post(
            title="SQL vs NoSQL for comment-heavy platforms",
            content="How do you choose the right storage for fast reads and moderation actions?",
            category=dbs,
            author=admin,
            created_at=datetime(2026, 2, 24),
        ),
    ]
    db.session.add_all(posts)
    db.session.commit()


def warmup_sentiment_model():
    probe = analyze_with_sentiment_service("Service warmup comment for sentiment analysis.")
    return bool(probe.get("service_reachable")) and probe.get("engine") == "ml"


def backfill_comment_timestamps():
    comments = Comment.query.filter(Comment.created_at.is_(None)).all()
    if not comments:
        return

    for comment in comments:
        fallback = comment.post.created_at if comment.post and comment.post.created_at else datetime.utcnow()
        comment.created_at = fallback
    db.session.commit()


def backfill_sentiment_for_legacy_comments(upgrade_fallback=False):
    base_condition = (
        (Comment.sentiment_label.is_(None))
        | (Comment.sentiment_score.is_(None))
        | (Comment.sentiment_model.is_(None))
        | (Comment.sentiment_source.is_(None))
        | (Comment.sentiment_negative.is_(None))
        | (Comment.sentiment_neutral.is_(None))
        | (Comment.sentiment_positive.is_(None))
    )

    if upgrade_fallback:
        comments = Comment.query.filter(base_condition | (Comment.sentiment_model == "lexical-fallback")).all()
    else:
        comments = Comment.query.filter(base_condition).all()

    if not comments:
        return

    for comment in comments:
        analyze_comment_sentiment(comment)
    db.session.commit()


def bootstrap_database():
    global bootstrap_done
    if bootstrap_done:
        return

    with bootstrap_lock:
        if bootstrap_done:
            return
        db.create_all()
        ensure_comment_sentiment_columns()
        ensure_roles()
        create_initial_users()
        seed_discussion_data()
        backfill_comment_timestamps()
        ml_available = warmup_sentiment_model()
        backfill_sentiment_for_legacy_comments(upgrade_fallback=ml_available)
        bootstrap_done = True


@app.after_request
def collect_stats(response):
    endpoint_name = request.endpoint or "unknown"
    method_name = request.method
    status_code = str(response.status_code)

    request_started = getattr(g, "request_started", None)
    if http_requests_total_metric:
        http_requests_total_metric.labels(method_name, endpoint_name, status_code).inc()
    if http_request_duration_metric and request_started is not None:
        duration = max(0.0, time.perf_counter() - request_started)
        http_request_duration_metric.labels(method_name, endpoint_name).observe(duration)

    with stats_lock:
        request_counter["total"] += 1
        status_counter[status_code] += 1
    return response


@app.before_request
def track_request_start():
    g.request_started = time.perf_counter()


@app.before_request
def ensure_bootstrap():
    bootstrap_database()


@app.errorhandler(500)
def handle_internal_error(error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Internal server error"}), 500
    return error, 500


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    username = data.get("username")
    password = data.get("password")

    if not username or not password:
        return jsonify({"error": "Username and password are required"}), 400

    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        return jsonify({"error": "Invalid credentials"}), 401

    access_token = create_access_token(identity=user.id)
    return (
        jsonify(
            {
                "access_token": access_token,
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "role": normalize_role_name(user.role.name),
                },
            }
        ),
        200,
    )


@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json() or {}
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if len(username) < 3:
        return api_error("Username must be at least 3 characters", 400)
    if len(username) > 80:
        return api_error("Username is too long", 400)
    if not re.match(r"^[A-Za-z0-9_.-]+$", username):
        return api_error("Username contains unsupported characters", 400)
    if not email:
        return api_error("Email is required", 400)
    if len(email) > 120:
        return api_error("Email is too long", 400)
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return api_error("Email format is invalid", 400)
    if len(password) < 6:
        return api_error("Password must be at least 6 characters", 400)
    if len(password) > 120:
        return api_error("Password is too long", 400)

    if User.query.filter_by(username=username).first():
        return api_error("Username already exists", 409)
    if User.query.filter_by(email=email).first():
        return api_error("Email already exists", 409)

    user_role = Role.query.filter_by(name="user").first()
    if not user_role:
        ensure_roles()
        user_role = Role.query.filter_by(name="user").first()
        if not user_role:
            return api_error("User role is not configured", 500)

    new_user = User(username=username, email=email)
    new_user.set_password(password)
    new_user.role = user_role
    db.session.add(new_user)
    db.session.commit()

    access_token = create_access_token(identity=new_user.id)
    return (
        jsonify(
            {
                "access_token": access_token,
                "user": {
                    "id": new_user.id,
                    "username": new_user.username,
                    "role": "user",
                },
            }
        ),
        201,
    )


@app.route("/api/users", methods=["GET"])
@jwt_required()
@role_required("admin")
def get_users():
    users = User.query.all()
    return (
        jsonify(
            [
                {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "role": normalize_role_name(user.role.name),
                }
                for user in users
            ]
        ),
        200,
    )


@app.route("/api/users/<int:user_id>/role", methods=["PUT"])
@jwt_required()
@role_required("admin")
def change_user_role(user_id):
    user = User.query.get_or_404(user_id)
    data = request.get_json() or {}
    role_name = normalize_role_name((data.get("role") or "").strip().lower())
    if role_name not in {"admin", "writer", "user"}:
        return jsonify({"error": "Unsupported role"}), 400

    role = Role.query.filter_by(name=role_name).first()
    if not role:
        return jsonify({"error": "Role not found"}), 404

    user.role = role
    db.session.commit()
    return jsonify({"message": f"Role for {user.username} updated to {role_name}"}), 200


@app.route("/api/categories", methods=["GET"])
def get_categories():
    categories = Category.query.all()
    return (
        jsonify(
            [
                {
                    "id": category.id,
                    "name": category.name,
                    "post_count": len(category.posts),
                }
                for category in categories
            ]
        ),
        200,
    )


@app.route("/api/categories", methods=["POST"])
@jwt_required()
@role_required("admin")
def create_category():
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()

    if not name:
        return jsonify({"error": "Category name is required"}), 400
    if len(name) > 100:
        return jsonify({"error": "Category name too long (max 100 chars)"}), 400
    if Category.query.filter_by(name=name).first():
        return jsonify({"error": "Category already exists"}), 409

    category = Category(name=name)
    db.session.add(category)
    db.session.commit()
    return jsonify({"id": category.id, "name": category.name}), 201


@app.route("/api/categories/<int:category_id>", methods=["GET"])
def get_category(category_id):
    category = Category.query.get_or_404(category_id)
    return jsonify({"id": category.id, "name": category.name, "post_count": len(category.posts)}), 200


@app.route("/api/categories/<int:category_id>", methods=["PUT"])
@jwt_required()
@role_required("admin")
def update_category(category_id):
    category = Category.query.get_or_404(category_id)
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()

    if not name:
        return jsonify({"error": "Category name is required"}), 400
    if len(name) > 100:
        return jsonify({"error": "Category name too long (max 100 chars)"}), 400
    existing = Category.query.filter(Category.id != category_id, Category.name == name).first()
    if existing:
        return jsonify({"error": "Category already exists"}), 409

    category.name = name
    db.session.commit()
    return jsonify({"id": category.id, "name": category.name}), 200


@app.route("/api/categories/<int:category_id>", methods=["DELETE"])
@jwt_required()
@role_required("admin")
def delete_category(category_id):
    category = Category.query.get_or_404(category_id)
    posts = Post.query.filter_by(category_id=category_id).all()
    for post in posts:
        Comment.query.filter_by(post_id=post.id).delete()
        db.session.delete(post)
    db.session.delete(category)
    db.session.commit()
    return jsonify({"message": f"Category '{category.name}' deleted"}), 200


@app.route("/api/posts", methods=["GET"])
def get_posts():
    category_id = request.args.get("category_id", type=int)
    if category_id:
        category = Category.query.get(category_id)
        if not category:
            return jsonify({"error": "Category not found"}), 404
        posts = Post.query.filter_by(category_id=category_id).all()
    else:
        posts = Post.query.all()

    return (
        jsonify(
            [
                {
                    "id": post.id,
                    "title": post.title,
                    "content": post.content,
                    "created_at": post.created_at.isoformat() if post.created_at else None,
                    "category_id": post.category_id,
                    "category_name": post.category.name if post.category else None,
                    "author": post.author.username if post.author else "unknown",
                    "author_id": post.author_id,
                    "comment_count": len(post.comments),
                }
                for post in posts
            ]
        ),
        200,
    )


@app.route("/api/posts/<int:post_id>", methods=["GET"])
@jwt_required(optional=True)
def get_post(post_id):
    post = Post.query.get_or_404(post_id)
    current_user = get_current_user(optional=True)
    include_sentiment = user_has_role(current_user, "admin")
    ordered_comments = sorted(
        post.comments,
        key=lambda c: (
            c.created_at or datetime.min,
            c.id,
        ),
    )

    return (
        jsonify(
            {
                "id": post.id,
                "title": post.title,
                "content": post.content,
                "created_at": post.created_at.isoformat() if post.created_at else None,
                "category_id": post.category_id,
                "category_name": post.category.name if post.category else None,
                "author": post.author.username if post.author else "unknown",
                "author_id": post.author_id,
                "comment_count": len(post.comments),
                "comments": [serialize_comment(comment, include_sentiment) for comment in ordered_comments],
            }
        ),
        200,
    )


@app.route("/api/analytics/topics", methods=["GET"])
@jwt_required()
@role_required("admin")
def topic_sentiment_analytics():
    category_id = request.args.get("category_id", type=int)
    posts_query = Post.query
    if category_id is not None:
        posts_query = posts_query.filter_by(category_id=category_id)

    posts = posts_query.all()
    result = []
    for post in posts:
        comments = list(post.comments or [])
        counts = Counter({"positive": 0, "neutral": 0, "negative": 0})
        for comment in comments:
            if comment.sentiment_label in counts:
                counts[comment.sentiment_label] += 1

        labeled_total = counts["positive"] + counts["neutral"] + counts["negative"]
        if labeled_total > 0:
            dominant = max(("positive", "neutral", "negative"), key=lambda key: counts[key])
            distribution = {
                "positive": round(counts["positive"] / labeled_total, 4),
                "neutral": round(counts["neutral"] / labeled_total, 4),
                "negative": round(counts["negative"] / labeled_total, 4),
            }
        else:
            dominant = "none"
            distribution = {"positive": 0.0, "neutral": 0.0, "negative": 0.0}

        result.append(
            {
                "post_id": post.id,
                "title": post.title,
                "category_id": post.category_id,
                "category_name": post.category.name if post.category else None,
                "created_at": post.created_at.isoformat() if post.created_at else None,
                "total_comments": len(comments),
                "labeled_comments": labeled_total,
                "dominant_sentiment": dominant,
                "sentiment_counts": dict(counts),
                "sentiment_distribution": distribution,
            }
        )

    result.sort(key=lambda row: (row["total_comments"], row["created_at"] or ""), reverse=True)
    return jsonify({"topics": result}), 200


@app.route("/api/posts", methods=["POST"])
@jwt_required()
@role_required("admin", "writer")
def create_post():
    current_user = get_current_user(optional=False)
    data = request.get_json() or {}

    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    category_id = data.get("category_id")
    created_at_str = (data.get("created_at") or "").strip()

    if not title:
        return jsonify({"error": "Post title is required"}), 400
    if not content:
        return jsonify({"error": "Post content is required"}), 400
    if Post.query.filter_by(title=title).first():
        return jsonify({"error": "Post with this title already exists"}), 409

    if created_at_str:
        if not Post.is_valid_date(created_at_str):
            return jsonify({"error": "Invalid date format. Use YYYY-MM-DD"}), 400
        created_at = datetime.strptime(created_at_str, "%Y-%m-%d")
    else:
        created_at = datetime.utcnow()

    category = None
    if category_id is not None:
        category = Category.query.get(category_id)
        if not category:
            return jsonify({"error": f"Category with id {category_id} not found"}), 404

    post = Post(
        title=title,
        content=content,
        created_at=created_at,
        category=category,
        author_id=current_user.id,
    )
    db.session.add(post)
    db.session.commit()

    return (
        jsonify(
            {
                "id": post.id,
                "title": post.title,
                "content": post.content,
                "created_at": post.created_at.isoformat(),
                "category_id": post.category_id,
                "category_name": post.category.name if post.category else None,
                "author_id": post.author_id,
            }
        ),
        201,
    )


@app.route("/api/posts/<int:post_id>", methods=["PUT"])
@jwt_required()
def update_post(post_id):
    current_user = get_current_user(optional=False)
    post = Post.query.get_or_404(post_id)

    is_admin = user_has_role(current_user, "admin")
    is_writer_owner = user_has_role(current_user, "writer") and post.author_id == current_user.id
    if not (is_admin or is_writer_owner):
        return jsonify({"error": "You can edit only your own posts"}), 403

    data = request.get_json() or {}
    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    category_id = data.get("category_id")
    created_at_str = (data.get("created_at") or "").strip()

    if title:
        existing = Post.query.filter(Post.title == title, Post.id != post.id).first()
        if existing:
            return jsonify({"error": "Post with this title already exists"}), 409
        post.title = title

    if content:
        post.content = content

    if created_at_str:
        if not Post.is_valid_date(created_at_str):
            return jsonify({"error": "Invalid date format. Use YYYY-MM-DD"}), 400
        post.created_at = datetime.strptime(created_at_str, "%Y-%m-%d")

    if category_id is not None:
        if not is_admin:
            return jsonify({"error": "Writers cannot change discussion categories"}), 403

        if category_id == 0:
            post.category_id = None
        else:
            category = Category.query.get(category_id)
            if not category:
                return jsonify({"error": f"Category with id {category_id} not found"}), 404
            post.category_id = category_id

    db.session.commit()
    return (
        jsonify(
            {
                "id": post.id,
                "title": post.title,
                "content": post.content,
                "created_at": post.created_at.isoformat() if post.created_at else None,
                "category_id": post.category_id,
                "author_id": post.author_id,
            }
        ),
        200,
    )


@app.route("/api/posts/<int:post_id>", methods=["DELETE"])
@jwt_required()
def delete_post(post_id):
    current_user = get_current_user(optional=False)
    post = Post.query.get_or_404(post_id)

    is_admin = user_has_role(current_user, "admin")
    is_writer_owner = user_has_role(current_user, "writer") and post.author_id == current_user.id
    if not (is_admin or is_writer_owner):
        return jsonify({"error": "You can delete only your own posts"}), 403

    Comment.query.filter_by(post_id=post.id).delete()
    db.session.delete(post)
    db.session.commit()
    return jsonify({"message": f"Post '{post.title}' deleted"}), 200


@app.route("/api/posts/<int:post_id>/comments", methods=["POST"])
@jwt_required()
@role_required("admin", "writer", "user")
def create_comment(post_id):
    current_user = get_current_user(optional=False)
    Post.query.get_or_404(post_id)

    data = request.get_json() or {}
    text_value = (data.get("text") or "").strip()
    if not text_value:
        return jsonify({"error": "Comment cannot be empty"}), 400

    comment = Comment(text=text_value, post_id=post_id, author_id=current_user.id)
    analyze_comment_sentiment(comment)
    db.session.add(comment)
    db.session.commit()

    return jsonify(serialize_comment(comment, include_sentiment=user_has_role(current_user, "admin"))), 201


@app.route("/api/comments/<int:comment_id>", methods=["PUT"])
@jwt_required()
@role_required("admin")
def update_comment(comment_id):
    comment = Comment.query.get_or_404(comment_id)
    data = request.get_json() or {}
    text_value = (data.get("text") or "").strip()
    if not text_value:
        return jsonify({"error": "Comment cannot be empty"}), 400

    comment.text = text_value
    analyze_comment_sentiment(comment)
    db.session.commit()
    return jsonify(serialize_comment(comment, include_sentiment=True)), 200


@app.route("/api/comments/<int:comment_id>", methods=["DELETE"])
@jwt_required()
def delete_comment(comment_id):
    current_user = get_current_user(optional=False)
    comment = Comment.query.get_or_404(comment_id)

    if not user_has_role(current_user, "admin") and comment.author_id != current_user.id:
        return jsonify({"error": "You can delete only your own comments"}), 403

    db.session.delete(comment)
    db.session.commit()
    return jsonify({"message": "Comment deleted"}), 200


@app.route("/api/stats", methods=["GET"])
@app.route("/stats", methods=["GET"])
def stats():
    with stats_lock:
        total_requests = request_counter["total"]
        statuses = dict(status_counter)

    now = datetime.now(timezone.utc)
    uptime_seconds = int((now - started_at).total_seconds())
    return (
        jsonify(
            {
                "version": app.config["SERVICE_VERSION"],
                "started_at": started_at.isoformat(),
                "utc_now": now.isoformat(),
                "uptime_seconds": uptime_seconds,
                "request_count": total_requests,
                "status_codes": statuses,
                "sentiment": get_sentiment_service_info(),
                "telemetry_enabled": telemetry_enabled,
            }
        ),
        200,
    )


@app.route("/health", methods=["GET"])
def health():
    now = datetime.now(timezone.utc)
    uptime_seconds = int((now - started_at).total_seconds())
    return (
        jsonify(
            {
                "status": "ok",
                "service": "topicflow-app",
                "version": app.config["SERVICE_VERSION"],
                "uptime_seconds": uptime_seconds,
                "telemetry_enabled": telemetry_enabled,
            }
        ),
        200,
    )


@app.route("/metrics", methods=["GET"])
def metrics():
    if not generate_latest:
        payload = "# metrics backend is unavailable\n"
        return Response(payload, status=200, mimetype="text/plain")

    now = datetime.now(timezone.utc)
    uptime_seconds = int((now - started_at).total_seconds())
    if app_uptime_metric:
        app_uptime_metric.set(uptime_seconds)
    return Response(generate_latest(metrics_registry), status=200, mimetype=CONTENT_TYPE_LATEST)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/<path:path>")
def vue_app(path):
    if path.startswith("api/"):
        return jsonify({"error": "Not found"}), 404
    return render_template("index.html")


if __name__ == "__main__":
    with app.app_context():
        bootstrap_database()

    app.run(
        host=os.getenv("FLASK_HOST", "0.0.0.0"),
        port=int(os.getenv("FLASK_PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "1") == "1",
    )

