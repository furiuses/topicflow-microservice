# TopicFlow Technical Specification

## 1. Purpose
TopicFlow is a discussion platform where users create comments under posts and the system automatically performs sentiment analysis for each comment.

## 2. Services
- `topicflow-app`: main API gateway and business logic.
- `topicflow-sentiment`: isolated NLP microservice for sentiment classification.
- `sqlite` file storage: persistent data for users, roles, posts, comments, and sentiment outputs.

## 3. Functional Scope
- Authentication and registration.
- Role model: `admin`, `writer`, `user`.
- CRUD for categories, posts, comments (role-protected).
- Sentiment analysis for comments only.
- Topic-level sentiment analytics for admin.

## 4. Non-Functional Scope
- Dockerized runtime for reproducible deployment.
- Monitoring endpoints (`/health`, `/stats`, `/metrics`).
- Extendable monitoring stack with OpenTelemetry, Prometheus, and Grafana.
- Load-balancing scenarios for active/active and active/passive modes.

## 5. Environment Profiles
- `.env.development`
- `.env.test`
- `.env.production`

## 6. Build and Delivery
- CI pipeline validates tests, compose configs, and image build.
- Runtime packaging with `Dockerfile` and `Dockerfile.sentiment`.
