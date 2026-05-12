# E-Commerce Microservices API

REST API интернет-магазина на базе микросервисной архитектуры. Сервисы общаются через RabbitMQ (асинхронно) и HTTP через API Gateway (синхронно).

## Возможности

- Регистрация и аутентификация через JWT (access + refresh токены)
- Инвалидация токенов при logout через Redis blacklist
- Две роли: `admin` и `customer`
- Каталог товаров с фильтрацией по категориям и пагинацией
- Вложенные категории (дерево произвольной глубины)
- Управление заказами: создание, смена статуса, отмена
- Кэширование каталога в Redis
- Изменение остатков при создании и отмене заказа

## Стек

- **FastAPI** - веб-фреймворк
- **SQLAlchemy 2.0** (async) + **asyncpg** - работа с БД
- **PostgreSQL** - основная база данных
- **RabbitMQ** — асинхронное общение между сервисами
- **Redis** - кэш каталога товаров, хранение refresh-токенов, blacklist access-токенов
- **Alembic** - миграции
- **PyJWT** + **pwdlib** - аутентификация и хэширование паролей
- **httpx** — HTTP-клиент в api-gateway
- **aio-pika** — asyncio-клиент для RabbitMQ
- **Pydantic v2** - валидация данных
- **Docker Compose** - оркестрация сервисов

## Архитектура

```mermaid
graph TB
    subgraph Services
        Auth[auth-service]
        Catalog[catalog-service]
        Order[order-service]
    end

    subgraph Databases
        DB_A[(db_auth)]
        DB_C[(db_catalog)]
        DB_O[(db_orders)]
        Redis[(Redis Cache)]
    end

    %% Connections to DBs
    Auth --> DB_A
    Auth --> Redis
    Catalog --> DB_C
    Catalog --> Redis
    Order --> DB_O

    %% Global Infrastructure
    Rabbit[[RabbitMQ]]
    
    Services <--> Rabbit

    %% Стилизация узлов
    classDef service fill:#2196F3,stroke:#0b5e9e,stroke-width:2px,color:#fff,font-weight:bold
    classDef database stroke:#ffffff,stroke-width:2px,color:#fff
    classDef cache fill:#FF0000,stroke:#7A0210,stroke-width:2px,color:#fff
    classDef broker fill:#9C27B0,stroke:#4a148c,stroke-width:2px,color:#fff

    class Auth,Catalog,Order service
    class DB_A,DB_C,DB_O database
    class Redis cache
    class Rabbit broker
```

## События RabbitMQ

| Событие | Producer | Consumer | Описание |
|---|---|---|---|
| `order.created` | order-service | catalog-service | Проверка остатков после создания заказа |
| `order.confirmed` | catalog-service | order-service | Остатки списаны, заказ подтверждён |
| `order.rejected` | catalog-service | order-service | Недостаточно остатков, заказ отклонён |
| `order.cancelled` | order-service | catalog-service | Восстановление остатков при отмене |
| `user.deactivated` | auth-service | order-service | Отмена активных заказов деактивированного пользователя |

### Схема взаимодействия через события (Event-Driven)

```mermaid
sequenceDiagram
    participant Auth as Auth Service
    participant Order as Order Service
    participant Catalog as Catalog Service
    participant Rabbit as RabbitMQ

    Note over Order, Catalog: Создание заказа
    Order->>Rabbit: order.created (Producer)
    Rabbit-->>Catalog: order.created (Consumer)
    
    alt Товар в наличии
        Catalog->>Rabbit: order.confirmed (Producer)
        Rabbit-->>Order: order.confirmed (Consumer)
    else Товара нет
        Catalog->>Rabbit: order.rejected (Producer)
        Rabbit-->>Order: order.rejected (Consumer)
    end

    Note over Order, Catalog: Отмена заказа
    Order->>Rabbit: order.cancelled (Producer)
    Rabbit-->>Catalog: order.cancelled (Consumer)

    Note over Auth, Order: Администрирование
    Auth->>Rabbit: user.deactivated (Producer)
    Rabbit-->>Order: user.deactivated (Consumer)

```


## Быстрый старт

### Требования

- Docker и Docker Compose

#### Запуск

```bash
git clone https://github.com/marathozin/ecommerce-microservices.git
cd ecommerce-microservices

docker compose up --build -d
```

### Миграции

```bash
# auth-service
docker compose exec auth-service alembic upgrade head

# catalog-service
docker compose exec catalog-service alembic upgrade head

# order-service
docker compose exec order-service alembic upgrade head
```

API доступен на `http://localhost:8000`  
Swagger UI: `http://localhost:8000/docs`

### Локальный запуск

**Требования:** Python 3.12+, PostgreSQL, Redis

```bash
python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env

alembic revision --autogenerate -m "initial commit"
alembic upgrade head

uvicorn app.main:app --reload
```

### Документация
```
API Gateway:        http://localhost:8000/docs
Auth Service:       http://localhost:8001/docs
Catalog Service:    http://localhost:8002/docs
Order Service:      http://localhost:8003/docs
```

## Переменные окружения

Каждый сервис имеет свой `.env` файл. Ниже ключевые переменные.

**auth-service/.env**
```env
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=db_auth
POSTGRES_HOST=postgres

REDIS_HOST=redis
REDIS_PORT=6379

RABBITMQ_URL=amqp://rabbit:rabbit@rabbitmq:5672/
JWT_SECRET_KEY=change-in-production
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7
```

**catalog-service/.env**
```env
POSTGRES_DB=db_catalog
REDIS_HOST=redis
RABBITMQ_URL=amqp://rabbit:rabbit@rabbitmq:5672/
```

**order-service/.env**
```env
POSTGRES_DB=db_orders
RABBITMQ_URL=amqp://rabbit:rabbit@rabbitmq:5672/
```

**api-gateway/.env**
```env
AUTH_SERVICE_URL=http://auth-service:8001
CATALOG_SERVICE_URL=http://catalog-service:8002
ORDER_SERVICE_URL=http://order-service:8003
```

## API

Все запросы идут через Gateway на `http://localhost:8000`.

### Аутентификация

| Метод | URL |
|---|---|
| POST | `/api/v1/auth/register` |
| POST | `/api/v1/auth/login` |
| POST | `/api/v1/auth/refresh` |
| POST | `/api/v1/auth/logout` |

### Пользователи

| Метод | URL |
|---|---|
| GET | `/api/v1/users/me` |
| PATCH | `/api/v1/users/me` |
| GET | `/api/v1/users/` |
| GET | `/api/v1/users/{id}` |
| PATCH | `/api/v1/users/{id}` |

### Категории

| Метод | URL |
|---|---|
| GET | `/api/v1/categories/` |
| POST | `/api/v1/categories/` |
| PATCH | `/api/v1/categories/{id}` |
| DELETE | `/api/v1/categories/{id}` |

### Товары

| Метод | URL |
|---|---|
| GET | `/api/v1/products/` |
| GET | `/api/v1/products/{id}` |
| POST | `/api/v1/products/` |
| PATCH | `/api/v1/products/{id}` |
| DELETE | `/api/v1/products/{id}` |

### Заказы

| Метод | URL |
|---|---|
| GET | `/api/v1/orders/` |
| GET | `/api/v1/orders/{id}` |
| POST | `/api/v1/orders/` |
| PATCH | `/api/v1/orders/{id}/status` |
| DELETE | `/api/v1/orders/{id}` |

### Авторизация

Все защищённые запросы требуют заголовок:
```
Authorization: Bearer <access_token>
```
Gateway проверяет токен через auth-service и инжектирует в downstream запросы заголовки `X-User-Id`, `X-User-Role`, `X-User-Active`.

## Тесты

Каждый сервис тестируется изолированно. RabbitMQ мокается, Redis заменяется на FakeRedis.

### Требования

```bash
# Создать тестовые БД
createdb db_auth_test
createdb db_catalog_test
createdb db_orders_test
```

### Запуск

```bash
# Установить зависимости и запустить тесты для каждого сервиса
cd auth-service
pip install -r requirements.txt
python -m pytest

cd ../catalog-service
pip install -r requirements.txt
python -m pytest

cd ../order-service
pip install -r requirements.txt
python -m pytest

cd ../api-gateway
pip install -r requirements.txt
python -m pytest
```
