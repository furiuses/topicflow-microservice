# TopicFlow API Summary

## Auth
- `POST /api/register`
- `POST /api/login`

## Users
- `GET /api/users` (admin)
- `PUT /api/users/{user_id}/role` (admin)

## Categories
- `GET /api/categories`
- `POST /api/categories` (admin)
- `GET /api/categories/{category_id}`
- `PUT /api/categories/{category_id}` (admin)
- `DELETE /api/categories/{category_id}` (admin)

## Posts
- `GET /api/posts`
- `POST /api/posts` (admin, writer)
- `GET /api/posts/{post_id}`
- `PUT /api/posts/{post_id}`
- `DELETE /api/posts/{post_id}`

## Comments
- `POST /api/posts/{post_id}/comments`
- `PUT /api/comments/{comment_id}` (admin)
- `DELETE /api/comments/{comment_id}`

## Analytics
- `GET /api/analytics/topics` (admin)

## Monitoring and Health
- `GET /health`
- `GET /stats`
- `GET /api/stats`
- `GET /metrics`

## Sentiment Microservice
- `GET /health`
- `GET /info`
- `POST /analyze`
- `GET /metrics`
